import { formatAmount, parseAmount } from "../../lib/format.js";

export default function AmountInput({ id, value, onChange, className = "field font-mono", allowEmpty = false }) {
  const empty = String(value).trim() === "";
  const invalid = empty ? !allowEmpty : Number.isNaN(parseAmount(value));
  return (
    <span className="flex flex-col gap-0.5">
      <input
        id={id}
        inputMode="decimal"
        className={`${className} ${invalid ? "border-critical-text" : ""}`}
        value={value}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? `${id}-err` : undefined}
        onChange={(e) => onChange(e.target.value)}
        onBlur={() => { const n = parseAmount(value); if (!Number.isNaN(n)) onChange(formatAmount(n)); }}
      />
      {invalid && <span id={`${id}-err`} role="alert" className="text-tiny text-critical-text">{empty ? "Hãy nhập số" : "Không đọc được số. VD: 52.127 hoặc 52127,5"}</span>}
    </span>
  );
}
