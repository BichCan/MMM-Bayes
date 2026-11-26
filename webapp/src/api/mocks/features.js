import { qualityState, sortedRows } from "./quality.js";

const DAY = 86_400_000;
const toDate = (s) => new Date(`${s}T00:00:00Z`);
const fmt = (d) => d.toISOString().slice(0, 10);
const addDays = (s, n) => fmt(new Date(toDate(s).getTime() + n * DAY));

export const WEEKDAYS = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];


export function ruleDates(rule, year) {
  if (rule.type === "once") {
    const all = Array.from({ length: Math.max(1, rule.duration_days ?? 1) }, (_, i) => addDays(rule.start_date, i));
    return all.filter((d) => d.startsWith(`${year}-`));
  }
  const span = (start) => Array.from({ length: Math.max(1, rule.duration_days ?? 1) }, (_, i) => addDays(start, i));
  if (rule.type === "fixed") return span(fmt(new Date(Date.UTC(year, rule.month - 1, rule.day))));
  if (rule.type === "nth_weekday") {
    const first = new Date(Date.UTC(year, rule.month - 1, 1));
    let day;
    if (rule.nth === "last") {
      const last = new Date(Date.UTC(year, rule.month, 0));
      day = last.getUTCDate() - ((last.getUTCDay() - rule.weekday + 7) % 7);
    } else {
      day = 1 + ((rule.weekday - first.getUTCDay() + 7) % 7) + (Number(rule.nth) - 1) * 7;
    }
    return span(addDays(fmt(new Date(Date.UTC(year, rule.month - 1, day))), rule.offset_days ?? 0));
  }
  return null;
}

export function describeRule(rule) {
  if (rule.type === "once") return `Một lần: ${rule.start_date.slice(8, 10)}/${rule.start_date.slice(5, 7)}/${rule.start_date.slice(0, 4)}, kéo dài ${rule.duration_days} ngày`;
  if (rule.type === "fixed") return `Ngày ${String(rule.day).padStart(2, "0")}/${String(rule.month).padStart(2, "0")} hằng năm`;
  if (rule.type === "lunar") return `Ngày ${rule.day}/${rule.month} âm lịch hằng năm`;
  const nth = rule.nth === "last" ? "cuối" : `thứ ${rule.nth}`;
  const off = rule.offset_days ? ` ${rule.offset_days > 0 ? "+" : "−"} ${Math.abs(rule.offset_days)} ngày` : "";
  return `${WEEKDAYS[rule.weekday]} ${nth} của tháng ${rule.month}${off}${rule.duration_days > 1 ? `, kéo dài ${rule.duration_days} ngày` : ""}`;
}

const DEFAULT_EVENTS = () => [
  { id: "black-friday", name: "Black Friday", builtin: true, enabled: false, rule: { type: "nth_weekday", weekday: 4, nth: 4, month: 11, offset_days: 1, duration_days: 1 } },
  { id: "thanksgiving-cyber", name: "Thanksgiving – Cyber Monday", builtin: true, enabled: false, rule: { type: "nth_weekday", weekday: 4, nth: 4, month: 11, offset_days: 0, duration_days: 5 } },
  { id: "christmas", name: "Christmas (1/12 – 26/12)", builtin: true, enabled: false, rule: { type: "fixed", day: 1, month: 12, duration_days: 26 } },
  { id: "memorial-day", name: "Memorial Day", builtin: true, enabled: false, rule: { type: "nth_weekday", weekday: 1, nth: "last", month: 5, offset_days: -2, duration_days: 3 } },
  { id: "labor-day", name: "Labor Day", builtin: true, enabled: false, rule: { type: "nth_weekday", weekday: 1, nth: 1, month: 9, offset_days: -2, duration_days: 3 } },
  { id: "us-independence-day", name: "Quốc khánh Mỹ (4/7)", builtin: true, enabled: false, rule: { type: "fixed", day: 4, month: 7, duration_days: 1 } },
];


const DEFAULT_PRIOR = { median: 2.0, hdi_low: 1.2, hdi_high: 3.1 };
const LEARNED_PRIORS = {
  google_search: { median: 2.44, hdi_low: 0.29, hdi_high: 18.8 },
  google_shopping: { median: 2.1, hdi_low: 0.4, hdi_high: 11.2 },
  facebook: { median: 1.62, hdi_low: 0.31, hdi_high: 8.4 },
  instagram: { median: 1.35, hdi_low: 0.22, hdi_high: 7.9 },
  tiktok: { median: 1.18, hdi_low: 0.15, hdi_high: 9.3 },
};
const NO_MATCH_REASON = "Tên kênh không khớp rõ với kênh nào trong dữ liệu học được.";

const vi = (n) => String(n).replace(".", ",");
const rangeText = (p) => `${vi(p.median)} (${vi(p.hdi_low)} – ${vi(p.hdi_high)})`;
const withParams = (p) => ({ median: p.median, hdi_low: p.hdi_low, hdi_high: p.hdi_high, ...lognormalFrom(p) });

const LEARNED_INDUSTRIES = ["Apparel", "Beauty & Fitness", "Home & Garden"];

export function priorOptions(channel, industry) {
  const column = String(channel.column ?? "").toLowerCase();
  const matched = Object.keys(LEARNED_PRIORS).find((k) => column.includes(k));
  const name = (industry ?? "").trim();
  const known = LEARNED_INDUSTRIES.find((i) => i.toLowerCase() === name.toLowerCase());
  let reason = null;
  if (!matched) reason = NO_MATCH_REASON;
  else if (!known) reason = name ? `Ngành ${name} chưa có trong dữ liệu học được.` : "Dự án chưa chọn ngành.";
  const learned = reason
    ? null
    : {
        source: "learned",
        ...withParams(LEARNED_PRIORS[matched]),
        learned_channel: matched,
        learned_industry: known,
        n_companies: 12,
        n_companies_channel: 8,
        label: `Học được từ ngành ${known} (${matched}): ${rangeText(LEARNED_PRIORS[matched])}`,
      };
  return {
    learned,
    learned_unavailable_reason: reason,
    default: { source: "default", ...withParams(DEFAULT_PRIOR), label: `Mặc định: ${rangeText(DEFAULT_PRIOR)}` },
  };
}

export function resolvePrior(roiPrior, options) {
  if (roiPrior.source === "manual") return { source: "manual", ...withParams(roiPrior), label: `Tự nhập: ${rangeText(roiPrior)}` };
  if (roiPrior.source === "default") return options.default;
  if (options.learned) return options.learned;
  const reason = options.learned_unavailable_reason;
  return { ...options.default, fallback_reason: reason, label: `${options.default.label}. ${reason}` };
}

export function defaultTransform(channel) {
  return {
    channel_id: channel.id,
    adstock: "geometric",
    max_lag: 28,
    saturation: "hill",
    roi_prior: { source: "learned" },
  };
}


const states = {};
export function featuresState(projectId) {
  if (!states[projectId]) states[projectId] = { decisions: {}, events: DEFAULT_EVENTS(), transforms: {} };
  return states[projectId];
}

const median = (arr) => {
  const a = [...arr].sort((x, y) => x - y);
  const m = a.length >> 1;
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
};
const mean = (arr) => arr.reduce((a, b) => a + b, 0) / Math.max(arr.length, 1);

function windowOf(dates, enabledEvents) {
  const set = new Map();
  for (const ev of enabledEvents) {
    for (const y of [2023, 2024, 2025, 2026]) (ruleDates(ev.rule, y) ?? []).forEach((d) => set.set(d, ev.name));
  }
  return set;
}

export function detectAnomalies(projectId) {
  const q = qualityState(projectId);
  if (!q) return null;
  const f = featuresState(projectId);
  const rows = sortedRows(q).filter((r, i, a) => i === 0 || a[i - 1].date !== r.date);
  const series = rows.map((r) => ({ date: r.date, revenue: r.revenue }));
  const spendOf = (r) => ["google_search_spend", "google_shopping_spend", "google_pmax_spend", "meta_facebook_spend", "meta_instagram_spend", "tiktok_spend"].reduce((a, c) => a + (typeof r[c] === "number" && r[c] > 0 ? r[c] : 0), 0);
  const calendar = windowOf(
    rows.map((r) => r.date),
    f.events.filter((e) => e.enabled),
  );

  const spikes = [];
  for (let i = 14; i < rows.length - 14; i++) {
    const r = rows[i];
    if (typeof r.revenue !== "number" || r.revenue <= 0) continue;
    const base = median(
      [...rows.slice(i - 14, i), ...rows.slice(i + 1, i + 15)].map((x) => x.revenue).filter((x) => typeof x === "number" && x > 0),
    );
    const uplift = r.revenue / base - 1;
    if (uplift < 0.45) continue;
    const prevSpend = mean(rows.slice(Math.max(0, i - 28), i).map(spendOf));
    const ratio = prevSpend > 0 ? spendOf(r) / prevSpend : 1;
    const id = `spike-${r.date}`;
    spikes.push({
      id,
      date: r.date,
      uplift_pct: uplift,
      spend_ratio: ratio,
      spend_high: ratio >= 2.5,
      calendar_event: calendar.get(r.date) ?? null,
    });
  }

  const inRange = (a, b, shift = 0) => rows.filter((r) => r.date >= addDays(a, shift) && r.date <= addDays(b, shift));
  const after = inRange("2025-03-01", "2025-05-30");
  const before = inRange("2025-03-01", "2025-05-30", -365);
  const yoy = before.length ? mean(after.map((r) => r.revenue)) / mean(before.map((r) => r.revenue)) - 1 : 0;
  const spendYoy = before.length ? mean(after.map(spendOf)) / Math.max(mean(before.map(spendOf)), 1e-9) - 1 : 0;
  const regimes = yoy > 0.25 ? [{ id: "regime-A", letter: "A", start_date: "2025-03-01", yoy_pct: yoy, spend_pct: spendYoy, decision: f.decisions["regime-A"] ?? null }] : [];

  return { series, regimes, spikes };
}


export function lognormalFrom({ median: m, hdi_low: lo, hdi_high: hi }) {
  return { mu: Math.log(m), sigma: (Math.log(hi) - Math.log(lo)) / (2 * 1.881) };
}

export function lognormalPdf({ mu, sigma }, xMax = 6, n = 60) {
  return Array.from({ length: n + 1 }, (_, i) => {
    const x = (xMax * i) / n;
    const y = x <= 0 ? 0 : Math.exp(-((Math.log(x) - mu) ** 2) / (2 * sigma ** 2)) / (x * sigma * Math.sqrt(2 * Math.PI));
    return { x, y };
  });
}

export function lognormalLogPdf({ mu, sigma }, xMin, xMax, n = 60) {
  const lo = Math.log(xMin);
  const hi = Math.log(xMax);
  return Array.from({ length: n + 1 }, (_, i) => {
    const t = lo + ((hi - lo) * i) / n;
    return { x: Math.exp(t), y: Math.exp(-((t - mu) ** 2) / (2 * sigma ** 2)) / (sigma * Math.sqrt(2 * Math.PI)) };
  });
}

export function priorView(curves) {
  const list = Object.values(curves);
  const top = Math.max(...list.map((c) => c.hdi_high));
  const bottom = Math.min(...list.map((c) => c.hdi_low));
  const linearMax = top * 1.25;
  const logMin = bottom / 2;
  const logMax = top * 2;
  const mapCurves = (fn) => Object.fromEntries(Object.entries(curves).map(([k, c]) => [k, fn(c)]));
  return {
    linear: { x_min: 0, x_max: linearMax, curves: mapCurves((c) => lognormalPdf(c, linearMax)) },
    log: { x_min: logMin, x_max: logMax, curves: mapCurves((c) => lognormalLogPdf(c, logMin, logMax)) },
    summary: mapCurves((c) => ({ median: c.median, hdi_low: c.hdi_low, hdi_high: c.hdi_high })),
  };
}
