import { formatNumber } from "../../lib/format.js";

const fmt = (v, digits) => formatNumber(v, { min: digits, max: digits });

export function Uncertain({ value, digits = 1, suffix = "", className = "" }) {
  if (!value || value.mean == null || value.hdi_low == null || value.hdi_high == null) {
    return <span className={`font-mono text-ink-muted ${className}`}>Thiếu HDI</span>;
  }
  return (
    <span className={`font-mono ${className}`}>
      {fmt(value.mean, digits)}
      {suffix}{" "}
      <span className="text-caption text-ink-muted">
        ({fmt(value.hdi_low, digits)}–{fmt(value.hdi_high, digits)})
      </span>
    </span>
  );
}
