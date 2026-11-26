import { useState } from "react";
import { colorOf, fmt, fmtInt, STRIPES } from "./ui.jsx";

const W = 1000;
const L = 56;
const R = 984;

function niceMax(v) {
  const p = 10 ** Math.floor(Math.log10(v || 1));
  return Math.ceil(v / p) * p;
}

const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const MAX_TIME_MARKS = 8;

export function timeMarks(dates) {
  const half = (d) => `${d.slice(0, 4)}-${Number(d.slice(5, 7)) <= 6 ? 1 : 2}`;
  let marks = dates.map((_, i) => i).filter((i) => i > 0 && half(dates[i]) !== half(dates[i - 1]));
  if (marks.length < 2) marks = [...new Set([0, Math.floor((dates.length - 1) / 2), dates.length - 1])];
  const step = Math.ceil(marks.length / MAX_TIME_MARKS);
  return marks.filter((_, k) => k % step === 0);
}

export function forestAxisMax(values) {
  const top = Math.max(0, ...values.flatMap((v) => [v?.hdi_high ?? 0, v?.mean ?? 0]));
  return Math.max(4, Math.ceil(top / 4) * 4);
}

const CURSOR_STEP = { ArrowLeft: -1, ArrowRight: 1 };

function useCursor(count) {
  const [hover, setHover] = useState(null);
  const clamp = (i) => Math.max(0, Math.min(count - 1, i));
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    setHover(clamp(Math.round(((px - L) / (R - L)) * (count - 1))));
  };
  const props = {
    tabIndex: 0,
    className: "rounded-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand",
    style: { touchAction: "pan-y" },
    onPointerMove: at,
    onPointerDown: at,
    onPointerLeave: (e) => e.pointerType === "mouse" && setHover(null),
    onFocus: () => setHover((h) => h ?? count - 1),
    onBlur: () => setHover(null),
    onKeyDown: (e) => {
      let next;
      if (e.key in CURSOR_STEP) next = (hover ?? count - 1) + CURSOR_STEP[e.key];
      else if (e.key === "Home") next = 0;
      else if (e.key === "End") next = count - 1;
      else if (e.key === "Escape") return setHover(null);
      else return undefined;
      e.preventDefault();
      return setHover(clamp(next));
    },
  };
  return [hover, props];
}

const KEY_HINT = " Chọn biểu đồ rồi dùng phím mũi tên trái/phải để đọc từng kỳ.";

export function FitChart({ points, unit }) {
  const [hover, cursor] = useCursor(points.length);
  const H = 240;
  const T = 16;
  const B = 206;
  const max = niceMax(Math.max(...points.map((p) => Math.max(p.actual, p.pred_high ?? p.pred_mean))) * 1.02);
  const x = (i) => L + (i / Math.max(points.length - 1, 1)) * (R - L);
  const y = (v) => B - (Math.max(v, 0) / max) * (B - T);
  const line = (key) => points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p[key]).toFixed(1)}`).join(" ");
  const hasBand = points.every((p) => p.pred_low != null && p.pred_high != null);
  const bandPath = !hasBand ? "" : `${points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p.pred_high).toFixed(1)}`).join(" ")} ${[...points].reverse().map((p, i) => `L${x(points.length - 1 - i).toFixed(1)} ${y(p.pred_low).toFixed(1)}`).join(" ")} Z`;
  const ticks = [0, 0.5, 1].map((t) => max * t);
  const marks = timeMarks(points.map((p) => p.date)).map((i) => [points[i], i]);
  const h = hover != null ? points[hover] : null;

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${W} ${H + 18}`}
        width="100%"
        role="img"
        aria-label={`Doanh thu thật và dự đoán từ ${dmy(points[0].date)} đến ${dmy(points[points.length - 1].date)}.${KEY_HINT}`}
        {...cursor}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} y1={y(t)} x2={R} y2={y(t)} stroke="#d3dcd9" />
            <text x={L - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#5f6d6a">{fmtInt(t)}</text>
          </g>
        ))}
        {marks.map(([p, i]) => <text key={p.date} x={x(i)} y={H + 12} textAnchor="middle" fontSize="11" fill="#5f6d6a">{`${p.date.slice(5, 7)}/${p.date.slice(0, 4)}`}</text>)}
        {hasBand && <path d={bandPath} fill="#cde2fb" fillOpacity="0.7" />}
        <path d={line("actual")} fill="none" stroke="#43524f" strokeWidth="1" />
        <path d={line("pred_mean")} fill="none" stroke="#2a78d6" strokeWidth="1.75" />
        {h && (
          <g>
            <line x1={x(hover)} y1={T} x2={x(hover)} y2={B} stroke="#869490" strokeDasharray="3 3" />
            <circle cx={x(hover)} cy={y(h.actual)} r="3.5" fill="#43524f" />
            <circle cx={x(hover)} cy={y(h.pred_mean)} r="3.5" fill="#2a78d6" />
          </g>
        )}
      </svg>
      {h && (
        <div aria-live="polite" className="pointer-events-none absolute right-2 top-1 rounded-md border border-line bg-surface-card px-3 py-2 text-caption shadow-pop">
          <div className="font-semibold">{dmy(h.date)}</div>
          <div>Thực tế: <span className="font-mono">{fmtInt(h.actual)}</span> {unit}</div>
          <div>Dự đoán: <span className="font-mono">{fmtInt(h.pred_mean)}</span> {hasBand && <> ({fmtInt(h.pred_low)}–{fmtInt(h.pred_high)})</>}</div>
        </div>
      )}
    </div>
  );
}

const compact = (v) => (v >= 1e9 ? `${fmt(v / 1e9)}tỷ` : v >= 1e6 ? `${fmt(v / 1e6)}tr` : v >= 1e3 ? `${fmt(v / 1e3)}k` : fmt(v, 0));

export const COMPONENT_COLORS = { base: "#cad4d1", seasonality: "#bcd3ea", events: "#c9b8f0" };

export function DecompChart({ data, channels, names = {} }) {
  const [hover, cursor] = useCursor(data.weeks.length);
  const H = 260;
  const T = 12;
  const B = 232;
  const { weeks, components } = data;
  const colorFor = (id) => COMPONENT_COLORS[id] ?? colorOf(channels.findIndex((c) => c.id === id));
  const valueOf = (w, id) => (id === "base" || id === "seasonality" || id === "events" ? w[id] : w.channels[id]);
  const totals = weeks.map((w) => components.reduce((a, id) => a + valueOf(w, id), 0));
  const max = niceMax(Math.max(...totals) * 1.02);
  const x = (i) => L + (i / Math.max(weeks.length - 1, 1)) * (R - L);
  const y = (v) => B - (v / max) * (B - T);
  const layers = [];
  const cum = weeks.map(() => 0);
  for (const id of components) {
    const lower = [...cum];
    weeks.forEach((w, i) => { cum[i] += valueOf(w, id); });
    const upper = [...cum];
    const top = upper.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(" ");
    const bottom = lower.map((v, i) => `L${x(weeks.length - 1 - i).toFixed(1)} ${y(lower[weeks.length - 1 - i]).toFixed(1)}`).join(" ");
    layers.push({ id, d: `${top} ${bottom} Z` });
  }
  const ticks = [0, 0.5, 1].map((t) => max * t);
  const marks = timeMarks(weeks.map((w) => w.week)).map((i) => [weeks[i], i]);
  const h = hover != null ? weeks[hover] : null;
  return (
    <div className="relative">
    <svg
      viewBox={`0 0 ${W} ${H + 18}`}
      width="100%"
      role="img"
      aria-label={`Phân rã doanh thu theo tuần: nền, mùa vụ, sự kiện và từng kênh quảng cáo. Xem dạng bảng để có số liệu từng thành phần.${KEY_HINT}`}
      {...cursor}
    >
      {ticks.map((t) => (
        <g key={t}>
          <line x1={L} y1={y(t)} x2={R} y2={y(t)} stroke="#d3dcd9" />
          <text x={L - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#5f6d6a">{fmtInt(t)}</text>
        </g>
      ))}
      {layers.map((l) => <path key={l.id} d={l.d} fill={colorFor(l.id)} stroke="#fff" strokeWidth="0.5" />)}
      {marks.map(([w, i]) => <text key={w.week} x={x(i)} y={H + 12} textAnchor="middle" fontSize="11" fill="#5f6d6a">{`${w.week.slice(5, 7)}/${w.week.slice(0, 4)}`}</text>)}
      {h && <line x1={x(hover)} y1={T} x2={x(hover)} y2={B} stroke="#142422" strokeDasharray="3 3" />}
    </svg>
    {h && (
      <div aria-live="polite" className="pointer-events-none absolute right-2 top-1 max-h-[240px] overflow-hidden rounded-md border border-line bg-surface-card px-3 py-2 text-caption shadow-pop">
        <div className="font-semibold">Tuần {dmy(h.week)}</div>
        {[...components].reverse().map((id) => (
          <div key={id} className="flex items-center justify-between gap-4">
            <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="inline-block h-2 w-2 rounded-sm" style={{ background: colorFor(id) }} />{names[id] ?? id}</span>
            <span className="font-mono">{fmtInt(valueOf(h, id))}</span>
          </div>
        ))}
        <div className="mt-1 flex justify-between gap-4 border-t border-line pt-1 font-semibold"><span>Tổng</span><span className="font-mono">{fmtInt(totals[hover])}</span></div>
      </div>
    )}
    </div>
  );
}

export function Forest({ value, axisMax = 4, color, insufficient, label }) {
  const pctOf = (v) => `${Math.max(0, Math.min(100, (v / axisMax) * 100))}%`;
  const lo = Math.max(0, value.hdi_low);
  const hi = Math.min(axisMax, value.hdi_high);
  const clipped = value.hdi_high > axisMax;
  return (
    <div className="relative h-6 min-w-[180px]" role="img" aria-label={label}>
      {clipped && <span className="absolute -right-1 top-1/2 -translate-y-1/2 font-mono text-tiny text-ink-secondary" title={`Vượt trục: tới ${fmt(value.hdi_high)}`}>›</span>}
      <span className="absolute left-0 right-0 top-1/2 h-px bg-chart-axis" />
      <span className="absolute bottom-0 top-0 w-px bg-ink-secondary" style={{ left: pctOf(1) }} />
      <span
        className="absolute top-1/2 h-2.5 -translate-y-1/2 rounded-sm"
        style={{ left: pctOf(lo), width: `${Math.max(0.8, ((hi - lo) / axisMax) * 100)}%`, background: insufficient ? STRIPES : color, opacity: insufficient ? 1 : 0.35, border: insufficient ? "1px solid #869490" : undefined }}
      />
      <span
        className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full"
        style={{ left: pctOf(value.mean), background: insufficient ? "#fff" : color, border: `2px solid ${insufficient ? "#5f6d6a" : color}` }}
      />
    </div>
  );
}

export function ResponseCurve({ rc, color }) {
  const Wc = 300;
  const Hc = 150;
  const Lm = 34;
  const Bm = 128;
  const Tm = 10;
  const Rm = Wc - 8;
  const xMax = rc.curve[rc.curve.length - 1].spend;
  const yMax = Math.max(...rc.curve.map((p) => p.high)) * 1.05;
  const x = (v) => Lm + (v / xMax) * (Rm - Lm);
  const y = (v) => Bm - (v / yMax) * (Bm - Tm);
  const path = (key) => rc.curve.map((p, i) => `${i ? "L" : "M"}${x(p.spend).toFixed(1)} ${y(p[key]).toFixed(1)}`).join(" ");
  const band = `${path("high")} ${[...rc.curve].reverse().map((p) => `L${x(p.spend).toFixed(1)} ${y(p.low).toFixed(1)}`).join(" ")} Z`;
  const cx = x(rc.current_spend);
  const cy = y(rc.current_response);
  const half = rc.current_spend * 0.7;
  const slope = rc.mroi.mean;
  const at = (s) => rc.current_response + slope * (s - rc.current_spend);
  let s1 = Math.max(0, rc.current_spend - half);
  let s2 = Math.min(xMax, rc.current_spend + half);
  if (slope > 0) {
    s1 = Math.max(s1, rc.current_spend - rc.current_response / slope);
    s2 = Math.min(s2, rc.current_spend + (yMax - rc.current_response) / slope);
  }
  const t1 = { s: s1, r: at(s1) };
  const t2 = { s: s2, r: at(s2) };
  const dashed = rc.evidence === "insufficient";
  return (
    <svg viewBox={`0 0 ${Wc} ${Hc}`} width="100%" role="img" aria-label={`Đường phản hồi ${rc.name}: độ dốc tại mức chi hiện tại là ROI biên ${fmt(rc.mroi.mean)}`}>
      <line x1={Lm} y1={Bm} x2={Rm} y2={Bm} stroke="#b4c0bc" />
      <line x1={Lm} y1={Tm} x2={Lm} y2={Bm} stroke="#b4c0bc" />
      <path d={band} fill={dashed ? "#b4c0bc" : color} fillOpacity="0.18" />
      <path d={path("mean")} fill="none" stroke={dashed ? "#5f6d6a" : color} strokeWidth="2" strokeDasharray={dashed ? "5 3" : undefined} />
      <line x1={x(0)} y1={y(0)} x2={cx} y2={cy} stroke="#5f6d6a" strokeDasharray="3 3" />
      <line x1={x(t1.s)} y1={y(t1.r)} x2={x(t2.s)} y2={y(t2.r)} stroke="#142422" strokeWidth="1.5" />
      <circle cx={cx} cy={cy} r="4.5" fill="#fff" stroke="#142422" strokeWidth="2" />
      <line x1={cx} y1={Bm} x2={cx} y2={Bm + 4} stroke="#5f6d6a" />
      <text x={Lm} y={Bm + 14} textAnchor="middle" fontSize="9" fill="#5f6d6a">0</text>
      <text x={Math.min(Math.max(cx, Lm + 16), Rm - 60)} y={Bm + 14} textAnchor="middle" fontSize="9" fill="#142422">{fmtInt(rc.current_spend)}</text>
      <text x={Rm} y={Bm + 14} textAnchor="end" fontSize="9" fill="#5f6d6a">{fmtInt(xMax)} / ngày</text>
      <text x={Lm - 3} y={Tm + 8} textAnchor="end" fontSize="9" fill="#5f6d6a">{compact(yMax)}</text>
    </svg>
  );
}
