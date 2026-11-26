import { formatNumber } from "../../../lib/format.js";

const LINE = "#2a78d6";
const AXIS = "#b4c0bc";
const MUTED = "#5f6d6a";
const WIDTH = 360;
const HEIGHT = 156;
const LEFT = 12;
const RIGHT = WIDTH - 12;
const BASE = 112;
const PLOT_H = 100;
const STEPS = [1, 2, 2.5, 5, 10];

function ticks(min, max) {
  const span = max - min || 1;
  const mag = 10 ** Math.floor(Math.log10(span / 5));
  const step = (STEPS.find((s) => span / (s * mag) <= 6) ?? 10) * mag;
  const first = Math.ceil(min / step) * step;
  return Array.from({ length: Math.floor((max - first) / step + 1e-9) + 1 }, (_, i) => +(first + i * step).toPrecision(10));
}

const fmt = (v) => formatNumber(v, { max: Math.abs(v) < 1 ? 3 : 2 });

export default function DensityChart({ preview }) {
  if (!preview?.x?.length) return null;
  const { x: xs, density, summary } = preview;
  const xMin = xs[0];
  const xMax = xs[xs.length - 1];
  const yMax = Math.max(...density.filter(Number.isFinite)) || 1;
  const x = (v) => LEFT + ((v - xMin) / (xMax - xMin || 1)) * (RIGHT - LEFT);
  const y = (v) => BASE - (Math.min(v, yMax) / yMax) * PLOT_H;
  const line = xs.map((v, i) => `${i ? "L" : "M"}${x(v).toFixed(1)} ${y(density[i]).toFixed(1)}`).join(" ");
  const nearest = (v) => xs.reduce((best, cur, i) => (Math.abs(cur - v) < Math.abs(xs[best] - v) ? i : best), 0);
  const medianY = y(density[nearest(summary.median)]);
  const bandY = BASE + 8;
  return (
    <figure className="m-0 flex flex-col gap-2">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} width="100%" role="img"
        aria-label={`Mật độ prior: trung vị ${fmt(summary.median)}, HDI 94% từ ${fmt(summary.hdi_low)} đến ${fmt(summary.hdi_high)}`}>
        <path d={`${line} L${x(xMax)} ${BASE} L${x(xMin)} ${BASE} Z`} fill={LINE} fillOpacity="0.14" stroke="none" />
        <path d={line} fill="none" stroke={LINE} strokeWidth="2" />
        <line x1={LEFT} y1={BASE} x2={RIGHT} y2={BASE} stroke={AXIS} />
        <line x1={x(summary.median)} x2={x(summary.median)} y1={BASE} y2={medianY} stroke={LINE} strokeDasharray="3 2" />
        <line x1={x(summary.hdi_low)} x2={x(summary.hdi_high)} y1={bandY} y2={bandY} stroke={LINE} strokeWidth="3" strokeOpacity="0.55" strokeLinecap="round" />
        <circle cx={x(summary.median)} cy={bandY} r="3" fill={LINE} />
        {ticks(xMin, xMax).map((t) => (
          <text key={t} x={x(t)} y={HEIGHT - 4} textAnchor="middle" fontSize="10" fill={MUTED}>{fmt(t)}</text>
        ))}
      </svg>
      <figcaption className="grid grid-cols-3 gap-px rounded-sm border border-line bg-line text-caption">
        {[
          ["Trung bình", summary.mean != null ? fmt(summary.mean) : "Không có"],
          ["Trung vị", fmt(summary.median)],
          ["HDI 94%", `${fmt(summary.hdi_low)} đến ${fmt(summary.hdi_high)}`],
        ].map(([label, text]) => (
          <span key={label} className="flex flex-col bg-surface-card px-3 py-2">
            <span className="text-ink-secondary">{label}</span>
            <span className="font-mono text-data text-ink">{text}</span>
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
