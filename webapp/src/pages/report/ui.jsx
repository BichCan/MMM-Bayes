import { InsufficientBadge } from "../../components/ui/AsyncState.jsx";
import { formatNumber } from "../../lib/format.js";
import { SERIES_COLORS } from "../upload/MappingTable.jsx";

export const colorOf = (index) => SERIES_COLORS[index % SERIES_COLORS.length];

export const fmt = (n, d = 1) => formatNumber(n, { min: d });
export const fmtInt = (n) => fmt(n, 0);
export const hdiLabel = (prob) => `HDI ${Math.round((prob ?? 0.94) * 100)}%`;
export const pct = (p) => `${Math.round(p * 100)}%`;
export const range = (b, d = 1) => `${fmt(b.hdi_low, d)} – ${fmt(b.hdi_high, d)}`;

export function UnreliableTag({ meta }) {
  if (!meta || meta.reliable) return null;
  return <span className="inline-flex items-center rounded-sm border border-dashed border-warning-text bg-warning-bg px-1.5 py-0.5 text-tiny font-medium text-warning-text">Chưa đáng tin</span>;
}

export function SectionHead({ title, hint, meta, children }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex flex-col gap-0.5">
        <h2 className="m-0 flex flex-wrap items-center gap-2 text-section-title">
          {title}
          <UnreliableTag meta={meta} />
        </h2>
        {hint && <span className="max-w-[760px] text-caption text-ink-secondary">{hint}</span>}
      </div>
      {children}
    </div>
  );
}

export function Evidence({ row }) {
  return row.evidence === "insufficient" ? <InsufficientBadge /> : null;
}

export const STRIPES = "repeating-linear-gradient(135deg, #b4c0bc 0 4px, #e4eae8 4px 8px)";

export function Swatch({ color, insufficient }) {
  return <span aria-hidden="true" className="inline-block h-2.5 w-2.5 flex-none rounded-sm" style={insufficient ? { background: STRIPES, border: "1px solid #869490" } : { background: color }} />;
}
