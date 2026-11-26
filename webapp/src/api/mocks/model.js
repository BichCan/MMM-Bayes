import { effectiveChannels } from "../datasets.js";
import { projects, settings, workersStatus, hierarchyCatalog, companyProfiles } from "./data.js";
import { datasetOfProject } from "./datasets.js";
import { defaultTransform, featuresState, priorOptions, resolvePrior } from "./features.js";
import { logActivity } from "../activity.js";

export const STAGES = [
  { name: "Chuẩn bị dữ liệu", seconds: 3 },
  { name: "Khởi động sampler", seconds: 5 },
  { name: "Lấy mẫu", seconds: 18 },
  { name: "Tính kết quả", seconds: 5 },
  { name: "Chẩn đoán", seconds: 4 },
];
const TOTAL_S = STAGES.reduce((a, s) => a + s.seconds, 0);
const FAIL_AT_S = 8;
const STOP_DELAY_MS = 2000;

export const SAMPLER = { chains: 4, warmup: 1000, draws: 1000, target_accept: 0.9 };


const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const ADSTOCK = { geometric: "Geometric", weibull: "Weibull" };
const SATURATION = { hill: "Hill", logistic: "Logistic" };

export function buildConfig(projectId) {
  const project = projects[projectId];
  const dataset = datasetOfProject(projectId);
  if (!project || !dataset?.mapping.saved_at) return null;
  const f = featuresState(projectId);
  const channels = effectiveChannels(dataset);
  const regime = f.decisions["regime-A"];
  const calendar = f.events.filter((e) => e.enabled).map((e) => e.name);
  const profile = companyProfiles[projectId];
  const sub = hierarchyCatalog.industries.flatMap((i) => i.subindustries.map((s) => ({ ...s, industry: i.name }))).find((s) => s.id === profile?.subindustry_id);

  const components = [
    { id: "trend", label: "Trend linh hoạt", note: "Hấp thụ thay đổi mức doanh thu dài hạn, cố định theo thiết kế mô hình", help: "Xu hướng dài hạn được phép đổi độ dốc theo thời gian, hấp thụ thay đổi kinh doanh như đổi chế độ.", enabled: true },
    { id: "seasonality", label: "Mùa vụ năm và mùa vụ tuần", note: "Chu kỳ lặp lại theo năm và theo ngày trong tuần", enabled: true },
    {
      id: "calendar",
      label: "Sự kiện lịch",
      enabled: calendar.length > 0,
      note: calendar.length ? calendar.join(", ") : "Không có (chưa bật sự kiện nào)",
      reason: null,
      fix: { step: "features", label: "Sửa ở bước 3: Sự kiện lịch" },
    },
    {
      id: "channels",
      label: `Adstock và bão hòa cho ${channels.length} kênh`,
      enabled: true,
      note: "Theo cấu hình ở bước 3",
      fix: { step: "features", label: "Sửa ở bước 3: Adstock & bão hòa" },
      channels: channels.map((c) => {
        const t = f.transforms[c.id] ?? defaultTransform(c);
        const resolved = resolvePrior(t.roi_prior, priorOptions(c, project.company?.industry ?? null));
        return {
          id: c.id,
          name: c.name,
          group: c.group,
          adstock: ADSTOCK[t.adstock],
          max_lag: t.max_lag,
          saturation: SATURATION[t.saturation],
          prior: resolved.label,
          prior_source: resolved.source,
        };
      }),
    },
    { id: "noise", label: "Nhiễu Student-t", note: "Sai số đuôi dày, giảm ảnh hưởng của ngày bất thường còn sót", enabled: true },
    {
      id: "regime",
      label: "Đổi chế độ doanh thu",
      enabled: regime?.decision === "regime_shift",
      note: regime?.decision === "regime_shift" ? `Bậc thay đổi mức nền từ ${dmy(regime.start_date)}${regime.reason ? `, ${regime.reason}` : ""}` : "Không thêm bậc đổi chế độ",
      reason: regime?.decision === "regime_shift" ? null : regime ? "Bạn chọn giữ nguyên biến động." : "Không phát hiện hoặc chưa quyết định.",
      fix: { step: "features", label: "Sửa ở bước 3: Biến động doanh thu" },
    },
    {
      id: "prior",
      label: "Prior ROI theo ngành và kênh",
      enabled: !!sub,
      note: sub ? `${sub.industry} › ${sub.name}, theo hồ sơ doanh nghiệp` : "Ngành phụ mới, chưa có prior riêng; chỉ dùng prior ngành",
      reason: sub ? null : "Ngành phụ chưa có trong mô hình nền.",
      fix: { step: "upload", label: "Sửa hồ sơ doanh nghiệp ở bước 1" },
    },
  ];

  const channelRows = components.find((c) => c.id === "channels").channels;
  const body = { components: components.map((c) => [c.id, c.enabled, c.note, c.channels ?? null]), sampler: SAMPLER };
  let h = 0;
  for (const ch of JSON.stringify(body)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;

  return {
    config_hash: h.toString(16).padStart(8, "0"),
    components,
    prior_source: {
      industry: sub?.industry ?? hierarchyCatalog.industries.find((i) => i.id === profile?.industry_id)?.name ?? null,
      subindustry: sub?.name ?? profile?.new_subindustry_name ?? null,
      company: profile?.name ?? project.company?.name ?? null,
      model_version: hierarchyCatalog.model_version,
      n_companies: sub?.n_companies ?? null,
      sha256: null,
      channels_by_source: channelRows.reduce((acc, ch) => ({ ...acc, [ch.prior_source]: acc[ch.prior_source] + 1 }), { learned: 0, default: 0, manual: 0 }),
    },
    estimate_minutes: Math.max(3, Math.round(channels.length * 2 + 2)),
    sampler: SAMPLER,
  };
}


const stores = {};
let nextFitId = 1;
let nextJobId = 1;

export function fitStore(projectId) {
  if (!stores[projectId]) {
    stores[projectId] = { fits: [], confirmedHash: null };
    seed(projectId);
  }
  return stores[projectId];
}

function mkFit(projectId, over) {
  const store = stores[projectId];
  const fit = { id: nextFitId++, number: store.fits.length + 1, job_id: `job-${nextJobId++}`, project_id: Number(projectId), config_hash: "seed", mode: "ok", ...over };
  store.fits.push(fit);
  return fit;
}

function seed(projectId) {
  const now = Date.now();
  if (Number(projectId) === 1) {
    mkFit(projectId, { started_at: now - 26 * 3600_000, final: { status: "stopped", progress: 62, ended_at: now - 26 * 3600_000 + 14 * 60_000 + 48_000 } });
    mkFit(projectId, {
      started_at: now - 25 * 3600_000,
      mode: "error",
      final: { status: "failed", progress: 18, ended_at: now - 25 * 3600_000 + 125_000, error: sampleError() },
    });
  }
  if (Number(projectId) === 2) {
    const f = mkFit(projectId, { started_at: now - 3 * 24 * 3600_000, final: { status: "succeeded", progress: 100, ended_at: now - 3 * 24 * 3600_000 + 9 * 60_000 } });
    f.final.diagnostics = makeDiagnostics(projectId, f, false);
  }
}

function sampleError() {
  return {
    category: "data",
    step: "quality",
    target: "TikTok",
    title: "Kênh TikTok không có biến động chi tiêu",
    message: "Sau bước xử lý giá trị thiếu, chi tiêu TikTok bằng 0 ở mọi ngày, nên mô hình không ước lượng được tác động của kênh này.",
    raw: "ValueError: Constant column detected: tiktok_spend has zero variance after preprocessing.\n  File \"mmm/features.py\", line 212, in standardize\n    raise ValueError(f\"Constant column detected: {col} has zero variance\")",
    failed_stage: "Khởi động sampler",
  };
}

function stageStates(progressPct, failed) {
  let acc = 0;
  return STAGES.map((s) => {
    const start = (acc / TOTAL_S) * 100;
    acc += s.seconds;
    const end = (acc / TOTAL_S) * 100;
    let status = "pending";
    if (progressPct >= end) status = "done";
    else if (progressPct > start) status = failed ? "failed" : "running";
    else if (failed && progressPct >= start) status = "failed";
    return { name: s.name, status, pct: Math.max(0, Math.min(100, ((progressPct - start) / (end - start)) * 100)), seconds: s.seconds };
  });
}

function fmtElapsed(ms) {
  return Math.max(0, Math.round(ms / 1000));
}

export function computeJob(fit, now = Date.now()) {
  if (fit.final) return jobFromFinal(fit);
  const elapsedMs = now - fit.started_at;
  const sec = elapsedMs / 1000;
  const pctAt = (s) => Math.min(100, (s / TOTAL_S) * 100);

  if (fit.cancel_at) {
    const frozen = pctAt((fit.cancel_at - fit.started_at) / 1000);
    if (now - fit.cancel_at >= STOP_DELAY_MS) {
      finalize(fit, { status: "stopped", progress: Math.round(frozen), ended_at: fit.cancel_at + STOP_DELAY_MS });
      return jobFromFinal(fit);
    }
    return base(fit, { status: "stopping", progress: Math.round(frozen), elapsed_s: fmtElapsed(elapsedMs), stages: stageStates(frozen, false) });
  }
  if (fit.mode === "error" && sec >= FAIL_AT_S) {
    finalize(fit, { status: "failed", progress: Math.round(pctAt(FAIL_AT_S)), ended_at: fit.started_at + FAIL_AT_S * 1000, error: sampleError() });
    return jobFromFinal(fit);
  }
  if (sec >= TOTAL_S) {
    finalize(fit, { status: "succeeded", progress: 100, ended_at: fit.started_at + TOTAL_S * 1000 });
    return jobFromFinal(fit);
  }
  const progress = pctAt(sec);
  const running = sec >= 0.5;
  return base(fit, {
    status: running ? "running" : "queued",
    progress: Math.floor(progress),
    elapsed_s: fmtElapsed(elapsedMs),
    eta_s: Math.max(0, Math.round(TOTAL_S - sec)),
    divergences_so_far: fit.mode === "unreliable" && progress > 40 ? Math.min(7, Math.floor((progress - 40) / 8)) : 0,
    stages: stageStates(progress, false),
  });
}

function base(fit, over) {
  return { job_id: fit.job_id, fit_id: fit.id, number: fit.number, started_at: new Date(fit.started_at).toISOString(), eta_s: null, divergences_so_far: 0, error: null, ...over };
}

function jobFromFinal(fit) {
  const { status, progress, ended_at, error } = fit.final;
  return base(fit, {
    status,
    progress,
    elapsed_s: fmtElapsed(ended_at - fit.started_at),
    stages: stageStates(progress, status === "failed"),
    error: error ? { category: error.category, message: error.title } : null,
  });
}

function finalize(fit, final) {
  if (fit.final) return;
  fit.final = final;
  const p = projects[fit.project_id];
  const name = `lần fit #${fit.number}`;
  if (final.status === "succeeded") {
    final.diagnostics = makeDiagnostics(fit.project_id, fit, fit.mode === "unreliable");
    if (p) p.status = final.diagnostics.summary.passed ? "completed" : "warning";
    logActivity({ type: "fit", action: `Hoàn tất ${name}`, detail: final.diagnostics.summary.passed ? "Chẩn đoán đạt mọi ngưỡng" : "Chẩn đoán không đạt ngưỡng", project_id: fit.project_id, result: "saved" });
  } else if (final.status === "failed") {
    if (p) p.status = "error";
    logActivity({ type: "fit", action: "Fit thất bại", detail: final.error?.raw?.split("\n")[0], project_id: fit.project_id, result: "error" });
  } else if (final.status === "stopped") {
    if (p) p.status = "draft";
    logActivity({ type: "fit", action: `Dừng ${name} ở ${final.progress}%`, project_id: fit.project_id });
  }
  if (p) p.updated_at = new Date().toISOString();
  workersStatus.running_jobs = Math.max(0, Object.values(stores).flatMap((s) => s.fits).filter((x) => !x.final).length);
}

export function activeFit(projectId) {
  return fitStore(projectId).fits.find((f) => !f.final && (computeJob(f), !f.final)) ?? null;
}

export function startFit(projectId, { config_hash, mock }) {
  const store = fitStore(projectId);
  const fit = mkFit(projectId, { started_at: Date.now(), config_hash, mode: mock === "error" || mock === "unreliable" ? mock : "ok" });
  store.fits.sort((a, b) => a.number - b.number);
  const p = projects[projectId];
  p.current_step = "modeling";
  p.status = "processing";
  p.updated_at = new Date().toISOString();
  workersStatus.running_jobs = Object.values(stores).flatMap((s) => s.fits).filter((x) => !x.final).length;
  logActivity({ type: "fit", action: "Bắt đầu fit", detail: `Cấu hình #${fit.number}, đã xác nhận trước khi chạy`, project_id: Number(projectId), result: "running" });
  return fit;
}

export function findFit(fitId) {
  for (const s of Object.values(stores)) {
    const f = s.fits.find((x) => String(x.id) === String(fitId));
    if (f) return f;
  }
  return null;
}
export function findJob(jobId) {
  for (const s of Object.values(stores)) {
    const f = s.fits.find((x) => x.job_id === jobId);
    if (f) return f;
  }
  return null;
}


function rng(seed) {
  let s = seed;
  return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296;
}

export function makeDiagnostics(projectId, fit, unreliable) {
  const dataset = datasetOfProject(projectId);
  const channels = dataset ? effectiveChannels(dataset) : [];
  const rand = rng(fit.id * 7919 + 13);
  const th = settings.model_defaults;
  const names = [
    ...channels.flatMap((c) => [`ROI (${c.name})`, `Adstock (${c.name})`, `Bão hòa (EC50) (${c.name})`]),
    "σ ngành phụ (ROI)",
    "ν (Student-t)",
    "Trend, điểm gãy",
    "Mùa vụ năm",
    "Mùa vụ tuần",
    "Sự kiện, Black Friday",
  ];
  const params = names.map((name, i) => {
    const bad = unreliable && /Adstock/.test(name) && i < 12;
    const rhat = bad ? 1.03 + rand() * 0.01 : 1 + rand() * 0.006;
    const essBulk = bad ? 180 + rand() * 80 : 450 + rand() * 1900;
    const essTail = bad ? 200 + rand() * 90 : 480 + rand() * 1800;
    return {
      name,
      rhat: Math.round(rhat * 1000) / 1000,
      ess_bulk: Math.round(essBulk),
      ess_tail: Math.round(essTail),
      passed: rhat < th.rhat_max && essBulk >= th.ess_min && essTail >= th.ess_min,
    };
  });
  const divergences = unreliable ? 7 : 0;
  const maxRhat = Math.max(...params.map((p) => p.rhat));
  const minEss = Math.min(...params.map((p) => Math.min(p.ess_bulk, p.ess_tail)));
  const checks = {
    rhat: { value: maxRhat, threshold: th.rhat_max, passed: maxRhat < th.rhat_max },
    ess: { value: minEss, threshold: th.ess_min, passed: minEss >= th.ess_min },
    divergences: { value: divergences, threshold: th.divergences_max, passed: divergences <= th.divergences_max },
  };
  return {
    summary: { passed: checks.rhat.passed && checks.ess.passed && checks.divergences.passed, ...checks },
    parameters: params.sort((a, b) => Math.min(a.ess_bulk, a.ess_tail) - Math.min(b.ess_bulk, b.ess_tail)),
    acknowledged_unreliable: false,
  };
}

export function latestResultFit(projectId) {
  const fits = fitStore(projectId).fits;
  fits.forEach((f) => computeJob(f));
  return [...fits].reverse().find((f) => f.final?.status === "succeeded") ?? null;
}

export { TOTAL_S };
