import { datasetOfProject } from "./datasets.js";

const SPEND_COLS = [
  "google_search_spend",
  "google_shopping_spend",
  "google_pmax_spend",
  "meta_facebook_spend",
  "meta_instagram_spend",
  "tiktok_spend",
];
export const NUMERIC_COLS = ["revenue", ...SPEND_COLS];

const DAY = 86_400_000;
const toDate = (s) => new Date(`${s}T00:00:00Z`);
export const fmt = (d) => d.toISOString().slice(0, 10);
const addDays = (s, n) => fmt(new Date(toDate(s).getTime() + n * DAY));
const daysBetween = (a, b) => Math.round((toDate(b) - toDate(a)) / DAY);

function rng(seed) {
  let s = seed;
  return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296;
}

const REVENUE_SPIKES = { "2024-04-10": 1.64, "2024-11-29": 1.92, "2024-12-01": 1.51, "2025-06-09": 1.71, "2025-11-29": 1.88 };

function generateRows() {
  const rand = rng(20240101);
  const noise = (amp) => 1 + (rand() - 0.5) * 2 * amp;
  const missingDates = new Set(["2025-06-14", "2025-06-15", "2025-06-16", "2025-06-17"]);
  const rows = [];
  let id = 1;
  for (let i = 0; i < 731; i++) {
    const date = addDays("2024-01-01", i);
    if (missingDates.has(date)) continue;
    const dow = toDate(date).getUTCDay();
    const weekly = dow === 5 || dow === 6 ? 1.15 : 1;
    const spike = REVENUE_SPIKES[date] ?? 1;
    const regime = date >= "2025-03-01" ? 1.38 : 1;
    const row = {
      id: id++,
      date,
      revenue: Math.round(1200 * weekly * regime * spike * noise(0.12) * 100) / 100,
      google_search_spend: Math.round(210 * noise(0.1) * 100) / 100,
      google_shopping_spend: Math.round(95 * noise(0.1) * 100) / 100,
      google_pmax_spend: Math.round(150 * noise(0.1) * 100) / 100,
      meta_facebook_spend: Math.round(300 * noise(0.1) * 100) / 100,
      meta_instagram_spend: Math.round(88 * noise(0.1) * 100) / 100,
      tiktok_spend: Math.round(65 * noise(0.1) * 100) / 100,
    };
    if (date >= "2024-01-06" && date <= "2024-08-07") row.google_pmax_spend = null;
    if (date >= "2024-02-03" && date <= "2024-02-14") row.google_shopping_spend = null;
    if (date >= "2025-08-31" && date <= "2025-10-10") row.tiktok_spend = null;
    if (date === "2024-09-02") row.google_search_spend = -34.2;
    if (date === "2025-10-11") row.tiktok_spend = -12.5;
    if (date === "2025-10-12") row.tiktok_spend = -8.4;
    if (date === "2024-03-12") row.meta_facebook_spend = 14400;
    if (date === "2025-06-09") row.meta_facebook_spend = 940;
    if (date === "2024-09-05") row.google_search_spend = 2310;
    if (date === "2025-07-22") row.revenue = -1450;
    if (date === "2025-07-23") row.revenue = -980;
    rows.push(row);
    if (date === "2024-05-05") rows.push({ ...row, id: id++, revenue: Math.round(row.revenue * 0.4), google_search_spend: 80 });
    if (date === "2025-08-18") {
      rows.push({ ...row, id: id++, revenue: 300 });
      rows.push({ ...row, id: id++, revenue: 150 });
    }
  }
  return rows;
}

const states = {};

export function qualityState(projectId) {
  const dataset = datasetOfProject(projectId);
  if (!dataset) return null;
  if (!states[dataset.id]) {
    const rows = generateRows();
    states[dataset.id] = { rows, nextId: Math.max(...rows.map((r) => r.id)) + 1, actions: [], nextActionId: 1, dataset };
  }
  const s = states[dataset.id];
  s.dataset = dataset;
  return s;
}

export function channelLabel(dataset, col) {
  if (col === "revenue") return "Doanh thu";
  return dataset.mapping.channels.find((c) => c.column === col)?.name ?? col;
}

const byDate = (a, b) => (a.date === b.date ? a.id - b.id : a.date < b.date ? -1 : 1);

export function sortedRows(s) {
  return [...s.rows].sort(byDate);
}


export function structuralIssues(s) {
  const issues = [];
  const dup = new Map();
  for (const r of s.rows) dup.set(r.date, [...(dup.get(r.date) ?? []), r.id]);
  for (const [date, ids] of [...dup].sort()) if (ids.length > 1) issues.push({ kind: "duplicate", date, count: ids.length, row_ids: ids });
  for (const r of sortedRows(s)) {
    for (const col of SPEND_COLS) {
      if (typeof r[col] === "number" && r[col] < 0) issues.push({ kind: "negative", col, date: r.date, row_id: r.id, value: r[col] });
    }
  }
  return issues;
}

function missingDatesList(s) {
  const dates = [...new Set(s.rows.map((r) => r.date))].sort();
  if (!dates.length) return [];
  const have = new Set(dates);
  const out = [];
  for (let d = dates[0]; d <= dates[dates.length - 1]; d = addDays(d, 1)) if (!have.has(d)) out.push(d);
  return out;
}

const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const dm = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}`;

function longestRange(dates) {
  if (!dates.length) return null;
  let best = [dates[0], dates[0]];
  let cur = [dates[0], dates[0]];
  for (let i = 1; i < dates.length; i++) {
    if (daysBetween(dates[i - 1], dates[i]) === 1) cur[1] = dates[i];
    else cur = [dates[i], dates[i]];
    if (daysBetween(...cur) > daysBetween(...best)) best = [...cur];
  }
  return best[0] === best[1] ? dmy(best[0]) : `${dm(best[0])}–${dmy(best[1])}`;
}

export function missingSummary(s) {
  const total = new Set(s.rows.map((r) => r.date)).size;
  const rows = [];
  for (const col of NUMERIC_COLS) {
    const missing = sortedRows(s).filter((r) => r[col] == null);
    if (!missing.length) continue;
    const isSpend = col !== "revenue";
    rows.push({
      key: col,
      col,
      kind: isSpend ? "spend" : "revenue",
      count: missing.length,
      ratio: missing.length / total,
      longest: longestRange(missing.map((r) => r.date)),
      suggestion: isSpend ? "fill_zero" : "interpolate",
      hint: isSpend ? "kênh có thể chưa chạy" : null,
      handled: s.actions.some((a) => a.scope?.columns?.includes(col)),
    });
  }
  const md = missingDatesList(s);
  if (md.length) {
    rows.push({
      key: "__dates__",
      col: null,
      kind: "dates",
      count: md.length,
      ratio: md.length / (total + md.length),
      longest: longestRange(md),
      suggestion: "fill_missing_dates",
      hint: "chi tiêu điền 0",
      handled: false,
    });
  }
  return rows.sort((a, b) => b.count - a.count);
}

export function reliability(s) {
  const days = new Set(s.rows.map((r) => r.date)).size;
  const md = missingDatesList(s);
  const total = days + md.length;
  const spendCols = s.dataset.mapping.channels.map((c) => c.column);
  const spendOf = (col) => s.rows.reduce((sum, r) => sum + (typeof r[col] === "number" && r[col] > 0 ? r[col] : 0), 0);
  const totals = spendCols.map(spendOf);
  const grand = totals.reduce((a, b) => a + b, 0);
  const usable = grand > 0 ? spendCols.filter((_, i) => totals[i] / grand > 0.01) : [];
  const nonPos = sortedRows(s).filter((r) => typeof r.revenue === "number" && r.revenue <= 0);
  return [
    { id: "length", label: "Độ dài chuỗi", status: total >= 365 ? "ok" : "warn", value: `${total} ngày`, note: "Khuyến nghị ≥ 365 ngày" },
    {
      id: "channels",
      label: "Kênh dùng được",
      status: usable.length >= 1 ? "ok" : "warn",
      value: `${usable.length} / ${spendCols.length} kênh`,
      note: "Kênh chiếm > 1% tổng chi; cần ≥ 1 kênh",
    },
    {
      id: "continuity",
      label: "Liên tục theo ngày",
      status: md.length ? "warn" : "ok",
      value: md.length ? `Thiếu ${md.length} ngày` : "Đủ ngày",
      note: md.length ? `${longestRange(md)}, xem Giá trị thiếu` : "Không có ngày nào bị thiếu",
    },
    {
      id: "revenue",
      label: "Doanh thu ≤ 0",
      status: nonPos.length ? "warn" : "ok",
      value: nonPos.length ? `${nonPos.length} ngày, ${((nonPos.length / Math.max(days, 1)) * 100).toFixed(1).replace(".", ",")}%` : "Không có",
      note: "Chưa ánh xạ cột giảm giá nên mọi ngày doanh thu ≤ 0 đều bị cảnh báo",
      fix: nonPos.length ? { focus: nonPos[0].id, label: `Sửa ${nonPos.length} ngày trong bảng →` } : null,
    },
  ];
}

const median = (arr) => {
  const a = [...arr].sort((x, y) => x - y);
  const m = a.length >> 1;
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
};
const quantile = (sorted, q) => {
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  return sorted[lo] + (sorted[Math.min(lo + 1, sorted.length - 1)] - sorted[lo]) * (pos - lo);
};

export function outliers(s, { method = "iqr", k = 3 }) {
  const rows = sortedRows(s);
  const out = [];
  for (const col of NUMERIC_COLS) {
    for (let i = 0; i < rows.length; i++) {
      const v = rows[i][col];
      if (typeof v !== "number") continue;
      if (col === "revenue") {
        if (v < 0) out.push({ row_id: rows[i].id, date: rows[i].date, col, value: v, typical: median(rows.slice(Math.max(0, i - 14), i + 15).map((r) => r.revenue).filter((x) => typeof x === "number" && x > 0)), ratio: null, hint: "Hoàn hàng lớn? Thay bằng trung vị hoặc giữ" });
        continue;
      }
      const win = rows.slice(Math.max(0, i - 14), i + 15).map((r) => r[col]).filter((x) => typeof x === "number" && x >= 0);
      if (win.length < 10) continue;
      const sorted = [...win].sort((a, b) => a - b);
      const med = median(win);
      let bad;
      if (method === "mad") {
        const mad = median(win.map((x) => Math.abs(x - med))) * 1.4826 || 1e-9;
        bad = Math.abs(v - med) / mad > k;
      } else {
        const q1 = quantile(sorted, 0.25);
        const q3 = quantile(sorted, 0.75);
        bad = v > q3 + k * (q3 - q1) && v > med * 1.5;
      }
      if (bad && v >= 0) {
        const ratio = med > 0 ? v / med : null;
        out.push({
          row_id: rows[i].id,
          date: rows[i].date,
          col,
          value: v,
          typical: med,
          ratio,
          hint: ratio && ratio >= 20 ? "Nhiều khả năng lỗi nhập (thừa số 0)" : "Kiểm tra lại nguồn",
        });
      }
    }
  }
  return out;
}

export function issueRowIds(s) {
  const ids = { structural: new Set(), missing: new Set(), outlier: new Set() };
  for (const i of structuralIssues(s)) (i.row_ids ?? [i.row_id]).forEach((id) => ids.structural.add(id));
  for (const r of s.rows) if (NUMERIC_COLS.some((c) => r[c] == null)) ids.missing.add(r.id);
  for (const o of outliers(s, { method: "iqr", k: 3 })) ids.outlier.add(o.row_id);
  for (const r of s.rows) if (typeof r.revenue === "number" && r.revenue <= 0) ids.outlier.add(r.id);
  return ids;
}


export function colStats(s, col) {
  const vals = s.rows.map((r) => r[col]).filter((v) => typeof v === "number");
  return { mean: vals.reduce((a, b) => a + b, 0) / Math.max(vals.length, 1), median: vals.length ? median(vals) : 0 };
}

function interpolateCol(rows, col) {
  const changes = [];
  const idx = rows.map((r, i) => (typeof r[col] === "number" ? i : -1)).filter((i) => i >= 0);
  for (let i = 0; i < rows.length; i++) {
    if (rows[i][col] != null) continue;
    const prev = [...idx].reverse().find((j) => j < i);
    const next = idx.find((j) => j > i);
    let val;
    if (prev !== undefined && next !== undefined) val = rows[prev][col] + ((rows[next][col] - rows[prev][col]) * (i - prev)) / (next - prev);
    else val = rows[prev ?? next]?.[col];
    if (val !== undefined) changes.push({ row_id: rows[i].id, col, before: null, after: Math.round(val * 100) / 100 });
  }
  return changes;
}

const cellsOf = (body) => body.cells ?? [];

export function planAction(s, body) {
  const rows = sortedRows(s);
  const patch = { cells: [], deleted: [], inserted: [] };
  const label = (col) => channelLabel(s.dataset, col);
  let summary = "";

  switch (body.type) {
    case "fill_zero":
    case "fill_mean":
    case "fill_median":
    case "interpolate": {
      for (const col of body.columns ?? []) {
        if (body.type === "interpolate") {
          patch.cells.push(...interpolateCol(rows, col));
          continue;
        }
        const st = colStats(s, col);
        const val = body.type === "fill_zero" ? 0 : Math.round((body.type === "fill_mean" ? st.mean : st.median) * 100) / 100;
        for (const r of rows) if (r[col] == null) patch.cells.push({ row_id: r.id, col, before: null, after: val });
      }
      const how = { fill_zero: "Điền 0", fill_mean: "Điền trung bình", fill_median: "Điền trung vị", interpolate: "Nội suy tuyến tính" }[body.type];
      summary = `${how} cho ${patch.cells.length} ô trong ${(body.columns ?? []).map(label).join(", ")}`;
      break;
    }
    case "keep":
      summary = body.cells?.length ? `Giữ nguyên ${body.cells.length} giá trị ngoại lai` : `Giữ trống ${(body.columns ?? []).map(label).join(", ")}`;
      break;
    case "delete_rows": {
      const ids = new Set(body.row_ids ?? []);
      for (const col of body.columns ?? []) rows.filter((r) => r[col] == null).forEach((r) => ids.add(r.id));
      for (const c of cellsOf(body)) ids.add(c.row_id);
      patch.deleted = rows.filter((r) => ids.has(r.id)).map((r) => ({ ...r }));
      summary = `Xóa ${patch.deleted.length} dòng`;
      break;
    }
    case "merge_duplicates":
    case "keep_first": {
      for (const date of body.dates ?? []) {
        const group = rows.filter((r) => r.date === date);
        if (group.length < 2) continue;
        const [first, ...rest] = group;
        if (body.type === "merge_duplicates") {
          for (const col of NUMERIC_COLS) {
            const sum = group.reduce((a, r) => a + (typeof r[col] === "number" ? r[col] : 0), 0);
            if (sum !== first[col]) patch.cells.push({ row_id: first.id, col, before: first[col], after: Math.round(sum * 100) / 100 });
          }
        }
        patch.deleted.push(...rest.map((r) => ({ ...r })));
      }
      summary = `${body.type === "merge_duplicates" ? "Cộng gộp" : "Xóa, giữ dòng đầu"} cho ${(body.dates ?? []).length} ngày trùng (${patch.deleted.length} dòng bị loại)`;
      break;
    }
    case "set_value":
      for (const c of cellsOf(body)) patch.cells.push({ row_id: c.row_id, col: c.col, before: s.rows.find((r) => r.id === c.row_id)?.[c.col] ?? null, after: Number(body.value) });
      summary = `Đặt ${patch.cells.length} ô về ${body.value}`;
      break;
    case "replace_median":
    case "clip": {
      for (const c of cellsOf(body)) {
        const o = body.outliers?.find((x) => x.row_id === c.row_id && x.col === c.col);
        const row = s.rows.find((r) => r.id === c.row_id);
        if (!row) continue;
        const target = body.type === "replace_median" ? o?.typical : o ? o.typical * (body.clip_factor ?? 3) : null;
        if (target == null) continue;
        patch.cells.push({ row_id: c.row_id, col: c.col, before: row[c.col], after: Math.round(target * 100) / 100 });
      }
      summary = `${body.type === "replace_median" ? "Thay bằng trung vị" : "Cắt về ngưỡng"} cho ${patch.cells.length} giá trị`;
      break;
    }
    case "fill_missing_dates": {
      for (const date of missingDatesList(s)) {
        const row = { id: -1, date };
        const before = [...rows].reverse().find((r) => r.date < date);
        const after = rows.find((r) => r.date > date);
        const dist = (a, b) => daysBetween(a.date, b.date);
        for (const col of NUMERIC_COLS) {
          if (col === "revenue" && before && after) row[col] = Math.round((before.revenue + ((after.revenue - before.revenue) * dist(before, { date })) / dist(before, after)) * 100) / 100;
          else row[col] = col === "revenue" ? before?.revenue ?? 0 : 0;
        }
        patch.inserted.push(row);
      }
      summary = `Thêm ${patch.inserted.length} ngày bị thiếu (nội suy doanh thu, điền 0 chi tiêu)`;
      break;
    }
    default:
      throw new Error(`Thao tác không hỗ trợ: ${body.type}`);
  }
  return { patch, summary, affected_cells: patch.cells.length, affected_rows: new Set([...patch.cells.map((c) => c.row_id), ...patch.deleted.map((r) => r.id)]).size + patch.inserted.length };
}

export function applyPatch(s, patch) {
  for (const c of patch.cells) {
    const r = s.rows.find((x) => x.id === c.row_id);
    if (r) r[c.col] = c.after;
  }
  const del = new Set(patch.deleted.map((r) => r.id));
  s.rows = s.rows.filter((r) => !del.has(r.id));
  patch.inserted = patch.inserted.map((r) => ({ ...r, id: r.id > 0 ? r.id : s.nextId++ }));
  s.rows.push(...patch.inserted.map((r) => ({ ...r })));
}

export function undoPatch(s, patch) {
  const inserted = new Set(patch.inserted.map((r) => r.id));
  s.rows = s.rows.filter((r) => !inserted.has(r.id));
  for (const r of patch.deleted) if (!s.rows.some((x) => x.id === r.id)) s.rows.push({ ...r });
  for (const c of patch.cells) {
    const r = s.rows.find((x) => x.id === c.row_id);
    if (r) r[c.col] = c.before;
  }
}
