import { useEffect, useId, useRef, useState } from "react";
import { useFocusTrap } from "../../hooks/useFocusTrap.js";
import { formatInt, formatNumber } from "../../lib/format.js";


export function AdminHeader({ title, description, actions }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex max-w-[760px] flex-col gap-1">
        <h1 className="m-0 text-page-title">{title}</h1>
        {description && <p className="m-0 text-body text-ink-secondary">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function useDebounced(value, ms = 350) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

export function parseDecimal(text) {
  const s = String(text ?? "").trim().replace(",", ".");
  if (!/^-?(\d+\.?\d*|\.\d+)(e-?\d+)?$/i.test(s)) return NaN;
  return Number(s);
}

export const decimalText = (n) => (n == null || Number.isNaN(n) ? "" : String(n).replace(".", ","));

export function distributionText(distribution, params) {
  const parts = Object.entries(params ?? {}).map(([k, v]) => `${k} ${formatNumber(v, { max: 4 })}`);
  return `${distribution}(${parts.join(", ")})`;
}

export function Field({ label, error, hint, className = "", children }) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errId = error ? `${id}-err` : undefined;
  const describedBy = [hintId, errId].filter(Boolean).join(" ") || undefined;
  return (
    <div className={`flex min-w-0 flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="text-label">{label}</label>
      {children(id, describedBy)}
      {hint && !error && <span id={hintId} className="text-caption text-ink-muted">{hint}</span>}
      {error && <span id={errId} role="alert" className="text-caption text-critical-text">{error}</span>}
    </div>
  );
}

export function FormDialog({ open, title, description, submitLabel = "Lưu", busy = false, error, wide = false, onSubmit, onClose, children }) {
  const boxRef = useRef(null);
  const titleId = useId();
  useFocusTrap(boxRef, open);

  useEffect(() => {
    if (!open) return undefined;
    boxRef.current?.querySelector("input:not([disabled]), select:not([disabled]), textarea")?.focus();
    const onKey = (e) => e.key === "Escape" && !busy && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, busy, onClose]);

  if (!open) return null;
  const submit = (e) => {
    e.preventDefault();
    onSubmit();
  };
  return (
    <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-ink/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <form ref={boxRef} role="dialog" aria-modal="true" aria-labelledby={titleId} noValidate onSubmit={submit}
        className={`flex max-h-[calc(100vh-32px)] w-full ${wide ? "max-w-[920px]" : "max-w-[520px]"} flex-col gap-4 overflow-y-auto rounded-lg border border-line bg-surface-card p-6 shadow-pop`}>
        <div className="flex flex-col gap-1">
          <h2 id={titleId} className="m-0 text-section-title">{title}</h2>
          {description && <p className="m-0 text-data text-ink-secondary">{description}</p>}
        </div>
        {children}
        {error && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{error}</p>}
        <div className="flex justify-end gap-2 border-t border-line pt-4">
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={onClose}>Hủy</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Đang lưu…" : submitLabel}</button>
        </div>
      </form>
    </div>
  );
}

export function Pagination({ page, pageSize, total, onChange }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total === 0) return null;
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);
  return (
    <nav aria-label="Phân trang" className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-6 pt-3">
      <span className="font-mono text-caption text-ink-secondary">{formatInt(from)}–{formatInt(to)} trên {formatInt(total)}</span>
      <div className="flex items-center gap-2">
        <button type="button" className="btn btn-secondary btn-sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>Trang trước</button>
        <span className="font-mono text-caption text-ink-secondary">Trang {page}/{pages}</span>
        <button type="button" className="btn btn-secondary btn-sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>Trang sau</button>
      </div>
    </nav>
  );
}

export function FilterSelect({ label, value, options, allLabel = "Tất cả", onChange }) {
  const id = useId();
  return (
    <div className="flex min-w-[150px] flex-[1_1_160px] flex-col gap-1">
      <label htmlFor={id} className="text-label">{label}</label>
      <select id={id} className="field" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{allLabel}</option>
        {Object.entries(options).map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </div>
  );
}

export function SearchBox({ label = "Tìm kiếm", placeholder, value, onChange }) {
  const id = useId();
  return (
    <div className="flex min-w-[220px] flex-[2_1_260px] flex-col gap-1">
      <label htmlFor={id} className="text-label">{label}</label>
      <input id={id} type="search" className="field" placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  );
}

export function ActionMessage({ message }) {
  if (!message?.text) return null;
  const err = message.type === "error";
  return <span role={err ? "alert" : "status"} className={`text-data ${err ? "text-critical-text" : "text-good-text"}`}>{message.text}</span>;
}

export function YesNo({ value, yes = "Có", no = "Không" }) {
  return value
    ? <span className="inline-flex items-center gap-1 text-label text-good-text"><CheckIcon />{yes}</span>
    : <span className="text-label text-ink-muted">{no}</span>;
}

function CheckIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

export function GuardedButton({ disabledReason, className, onClick, children }) {
  if (!disabledReason) return <button type="button" className={className} onClick={onClick}>{children}</button>;
  return (
    <span title={disabledReason} className="inline-flex">
      <button type="button" className={className} disabled>
        {children}
        <span className="sr-only"> ({disabledReason})</span>
      </button>
    </span>
  );
}
