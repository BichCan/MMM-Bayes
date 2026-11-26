import { effectiveChannels } from "../datasets.js";
import { companyProfiles, hierarchyCatalog, projects, settings } from "./data.js";
import { datasetOfProject } from "./datasets.js";
import { featuresState, ruleDates } from "./features.js";
import { findFit } from "./model.js";
import { qualityState, sortedRows } from "./quality.js";

const PRESETS = [
  { roi: 2.4, w: [0.6, 0.7], mroi: 1.9, mw: [0.6, 0.7], p: 0.99, c: 7.1, cw: [1.9, 1.9] },
  { roi: 1.9, w: [0.6, 0.7], mroi: 1.0, mw: [0.4, 0.4], p: 0.98, c: 3.4, cw: [1.2, 1.3] },
  { roi: 1.4, w: [0.5, 0.6], mroi: 1.9, mw: [0.8, 1.0], p: 0.91, c: 2.6, cw: [1.1, 1.2] },
  { roi: 1.6, w: [0.5, 0.6], mroi: 0.5, mw: [0.2, 0.3], p: 0.96, c: 2.9, cw: [1.0, 1.1] },
  { roi: 1.1, w: [0.7, 0.8], mroi: 1.5, mw: [1.1, 1.5], p: 0.58, c: 1.2, cw: [0.8, 0.9] },
  { roi: 0.9, w: [0.8, 1.3], mroi: 1.0, mw: [0.9, 1.6], p: 0.45, c: 0.8, cw: [0.7, 1.1] },
];

export const hdiProb = () => settings.model_defaults.hdi_prob;
const r2 = (x) => Math.round(x * 100) / 100;
const band = (mean, [lo, hi], min = 0) => ({ mean: r2(mean), hdi_low: r2(Math.max(min, mean - lo)), hdi_high: r2(mean + hi) });

export const PERIODS = {
  all: { label: "Toàn bộ dữ liệu", from: null, to: null, factor: 1 },
  y2025: { label: "Năm 2025", from: "2025-01-01", to: "2025-12-31", factor: 1.06 },
  y2024: { label: "Năm 2024", from: "2024-01-01", to: "2024-12-31", factor: 0.94 },
};
export const periodOf = (q) => {
  if (PERIODS[q.period]) return PERIODS[q.period];
  const year = /^y(\d{4})$/.exec(q.period ?? "")?.[1];
  return year ? { label: `Năm ${year}`, from: `${year}-01-01`, to: `${year}-12-31`, factor: 1 } : PERIODS.all;
};

function avgDailySpend(projectId, channel, dataset, rows) {
  const cols = channel.group
    ? channel.members.map((id) => dataset.mapping.channels.find((c) => c.id === id)?.column).filter(Boolean)
    : [channel.column];
  const vals = rows.map((r) => cols.reduce((a, c) => a + (typeof r[c] === "number" && r[c] > 0 ? r[c] : 0), 0));
  return Math.max(1, vals.reduce((a, b) => a + b, 0) / Math.max(vals.length, 1));
}

function context(fitId) {
  const fit = findFit(fitId);
  if (!fit?.final?.diagnostics) return null;
  const projectId = fit.project_id;
  const dataset = datasetOfProject(projectId);
  const q = qualityState(projectId);
  if (!dataset || !q) return null;
  const seen = new Set();
  const rows = sortedRows(q).filter((r) => (seen.has(r.date) ? false : seen.add(r.date)));
  const channels = effectiveChannels(dataset).map((c, i) => ({ ...c, preset: PRESETS[i % PRESETS.length], index: i }));
  const d = fit.final.diagnostics;
  return { fit, projectId, dataset, rows, channels, diag: d };
}

function trainingWindow(fitId) {
  const points = fitVsActual(fitId, PERIODS.all)?.points ?? [];
  return { date_from: points[0]?.date ?? null, date_to: points[points.length - 1]?.date ?? null, step_days: 1 };
}

export function fitMeta(fitId) {
  const c = context(fitId);
  if (!c) return null;
  const project = projects[c.projectId];
  const profile = companyProfiles[c.projectId];
  const sub = hierarchyCatalog.industries.flatMap((i) => i.subindustries.map((s) => ({ ...s, industry: i.name }))).find((s) => s.id === profile?.subindustry_id);
  return {
    fit_id: c.fit.id,
    number: c.fit.number,
    project_name: project?.name,
    company: project?.company?.name ?? null,
    industry: sub?.industry ?? project?.company?.industry ?? null,
    subindustry: sub?.name ?? project?.company?.subindustry ?? null,
    is_new_subindustry: !sub,
    n_companies: sub?.n_companies ?? null,
    currency: profile?.currency ?? null,
    hdi_prob: hdiProb(),
    reliable: c.diag.summary.passed,
    acknowledged_unreliable: c.diag.acknowledged_unreliable,
    channels: c.channels.map((ch) => ({ id: ch.id, name: ch.name, group: ch.group })),
    ...trainingWindow(fitId),
  };
}

function evidenceOf(roi, p) {
  return roi.hdi_low < 1 && roi.hdi_high > 1 && p > 0.1 && p < 0.9 ? "insufficient" : "sufficient";
}

export function roiTable(fitId, period) {
  const c = context(fitId);
  if (!c) return null;
  const f = period.factor;
  return c.channels.map((ch) => {
    const p = ch.preset;
    const roi = band(p.roi * f, p.w);
    const mroi = band(p.mroi, p.mw);
    return {
      id: ch.id,
      name: ch.name,
      group: ch.group,
      index: ch.index,
      roi,
      p_gt_1: p.p,
      contribution_pct: band(p.c * f, p.cw),
      mroi,
      evidence: evidenceOf(roi, p.p),
    };
  });
}

export function summary(fitId, period) {
  const c = context(fitId);
  if (!c) return null;
  const table = roiTable(fitId, period);
  const f = period.factor;
  const total = table.reduce((a, t) => a + t.contribution_pct.mean, 0);
  const insufficient = table.filter((t) => t.evidence === "insufficient").map((t) => t.name);
  return {
    revenue_from_ads_pct: band(total, [4.6, 5.8]),
    roi_total: band(1.7 * f, [0.3, 0.4]),
    hdi_method: "per_draw",
    insufficient_channels: insufficient,
    total_channels: table.length,
  };
}

function inPeriod(date, period) {
  return (!period.from || date >= period.from) && (!period.to || date <= period.to);
}

export function fitVsActual(fitId, period) {
  const c = context(fitId);
  if (!c) return null;
  const rows = c.rows.filter((r) => inPeriod(r.date, period));
  const pts = rows.map((r, i) => {
    const win = rows.slice(Math.max(0, i - 3), i + 4).map((x) => (x.revenue > 0 ? x.revenue : r.revenue));
    const smooth = win.reduce((a, b) => a + b, 0) / win.length;
    const pred = Math.max(0, 0.3 * (r.revenue > 0 ? r.revenue : smooth) + 0.7 * smooth);
    const half = pred * 0.12;
    return { date: r.date, actual: r2(r.revenue), pred_mean: r2(pred), pred_low: r2(pred - half), pred_high: r2(pred + half) };
  });
  const inside = pts.filter((p) => p.actual >= p.pred_low && p.actual <= p.pred_high).length;
  return { points: pts, coverage: pts.length ? inside / pts.length : 0 };
}

const weekStart = (date) => {
  const d = new Date(`${date}T00:00:00Z`);
  const shift = (d.getUTCDay() + 6) % 7;
  d.setUTCDate(d.getUTCDate() - shift);
  return d.toISOString().slice(0, 10);
};

export function decomposition(fitId, period) {
  const c = context(fitId);
  if (!c) return null;
  const rows = c.rows.filter((r) => inPeriod(r.date, period));
  const f = featuresState(c.projectId);
  const eventDays = new Set(f.events.filter((e) => e.enabled).flatMap((e) => [2023, 2024, 2025, 2026].flatMap((y) => ruleDates(e.rule, y) ?? [])));
  const table = roiTable(fitId, period);
  const avg = Object.fromEntries(c.channels.map((ch) => [ch.id, avgDailySpend(c.projectId, ch, c.dataset, rows)]));
  const colsOf = (ch) => (ch.group ? ch.members.map((id) => c.dataset.mapping.channels.find((m) => m.id === id)?.column) : [ch.column]);
  const weeks = new Map();
  for (const r of rows) {
    const k = weekStart(r.date);
    const w = weeks.get(k) ?? { week: k, total: 0, days: [], event: 0 };
    w.total += Math.max(0, r.revenue);
    w.days.push(r);
    if (eventDays.has(r.date)) w.event += 1;
    weeks.set(k, w);
  }
  const out = [...weeks.values()].map((w, i) => {
    const channels = {};
    let ads = 0;
    for (const ch of c.channels) {
      const spend = w.days.reduce((a, r) => a + colsOf(ch).reduce((s, col) => s + (typeof r[col] === "number" && r[col] > 0 ? r[col] : 0), 0), 0) / w.days.length;
      const share = table.find((t) => t.id === ch.id).contribution_pct.mean / 100;
      const v = w.total * share * Math.pow(spend / avg[ch.id], 0.6);
      channels[ch.id] = r2(v);
      ads += v;
    }
    const seasonality = w.total * 0.09 * (1 + 0.3 * Math.sin((i * 2 * Math.PI) / 52));
    const events = w.event ? w.total * 0.08 : 0;
    const base = Math.max(0, w.total - ads - seasonality - events);
    return { week: w.week, base: r2(base), seasonality: r2(seasonality), events: r2(events), channels };
  });
  const sum = (get) => out.reduce((a, w) => a + get(w), 0);
  const totals = {
    base: sum((w) => w.base),
    seasonality: sum((w) => w.seasonality),
    events: sum((w) => w.events),
    ...Object.fromEntries(c.channels.map((ch) => [ch.id, sum((w) => w.channels[ch.id])])),
  };
  const bands = Object.fromEntries(Object.entries(totals).map(([k, v]) => [k, band(v, [v * 0.12, v * 0.14])]));
  return { weeks: out, components: ["base", "seasonality", "events", ...c.channels.map((ch) => ch.id)], totals: bands };
}

export function curveModels(fitId, period) {
  const c = context(fitId);
  if (!c) return null;
  const rows = c.rows.filter((r) => inPeriod(r.date, period));
  const table = roiTable(fitId, period);
  const revenuePerDay = rows.reduce((a, r) => a + Math.max(0, r.revenue), 0) / Math.max(rows.length, 1);
  const models = c.channels.map((ch) => {
    const t = table.find((x) => x.id === ch.id);
    const cur = avgDailySpend(c.projectId, ch, c.dataset, rows);
    const r = Math.min(1.9, Math.max(0.1, t.mroi.mean / t.roi.mean));
    const K2 = (cur * cur * r) / (2 - r);
    const V = (t.roi.mean * (cur * cur + K2)) / cur;
    return {
      id: ch.id,
      name: ch.name,
      group: ch.group,
      index: ch.index,
      cur,
      roi: t.roi,
      mroi: t.mroi,
      evidence: t.evidence,
      wLow: 1 - (t.roi.mean - t.roi.hdi_low) / t.roi.mean,
      wHigh: 1 + (t.roi.hdi_high - t.roi.mean) / t.roi.mean,
      y: (x) => (V * x * x) / (x * x + K2),
      dy: (x) => (2 * V * x * K2) / (x * x + K2) ** 2,
    };
  });
  return { models, revenuePerDay };
}

export function responseCurves(fitId, period) {
  const cm = curveModels(fitId, period);
  if (!cm) return null;
  return cm.models.map((m) => {
    const curve = Array.from({ length: 41 }, (_, i) => {
      const spend = (m.cur * 2 * i) / 40;
      return { spend: r2(spend), mean: r2(m.y(spend)), low: r2(m.y(spend) * m.wLow), high: r2(m.y(spend) * m.wHigh) };
    });
    return { id: m.id, name: m.name, group: m.group, index: m.index, curve, current_spend: r2(m.cur), current_response: r2(m.y(m.cur)), mroi: m.mroi, roi: m.roi, evidence: m.evidence };
  });
}
