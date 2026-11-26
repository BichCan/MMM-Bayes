import { useState } from "react";


export function Skeleton({ className = "", style }) {
  return <span aria-hidden="true" className={`skeleton ${className}`} style={style} />;
}

export function LoadingBlock({ label = "Đang tải", lines = 3, className = "" }) {
  return (
    <div className={`delayed-in flex flex-col gap-3 ${className}`} aria-busy="true" aria-label={label}>
      <Skeleton className="h-[18px] w-2/5" />
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className="h-10" />
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 5, label = "Đang tải bảng" }) {
  return (
    <div className="delayed-in flex flex-col" aria-busy="true" aria-label={label}>
      <Skeleton className="mb-2 h-4 w-1/3" />
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center gap-4 border-t border-line py-3">
          <Skeleton className="h-4 flex-[2]" />
          <Skeleton className="h-4 flex-1" />
          <Skeleton className="h-4 flex-1" />
        </div>
      ))}
    </div>
  );
}

export function ChartSkeleton({ height = 260, label = "Đang tải biểu đồ" }) {
  return (
    <div className="delayed-in flex flex-col gap-3" aria-busy="true" aria-label={label}>
      <Skeleton className="h-4 w-1/4" />
      <Skeleton style={{ height }} />
    </div>
  );
}

export function ReadoutSkeleton({ items = 3, label = "Đang tải số liệu" }) {
  return (
    <div className="delayed-in flex flex-wrap gap-4" aria-busy="true" aria-label={label}>
      {Array.from({ length: items }, (_, i) => <Skeleton key={i} className="h-[72px] min-w-[160px] flex-1" />)}
    </div>
  );
}

export function EmptyState({ title, description, action }) {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-10 text-center">
      <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#869490" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
      </svg>
      <h2 className="m-0 text-section-title">{title}</h2>
      {description && <p className="m-0 max-w-[420px] text-body text-ink-secondary">{description}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry, title = "Không tải được dữ liệu" }) {
  const [copied, setCopied] = useState(false);
  const message = error?.message || String(error || "Lỗi không xác định.");
  async function copy() {
    try {
      await navigator.clipboard.writeText(message);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div role="alert" className="flex flex-col gap-2.5 rounded-lg border border-critical-text bg-surface-card p-4">
      <span className="inline-flex items-center gap-2 text-body font-semibold text-critical-text">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true">
          <line x1="18" y1="6" x2="6" y2="18" />
          <line x1="6" y1="6" x2="18" y2="18" />
        </svg>
        {title}
      </span>
      <pre className="m-0 whitespace-pre-wrap rounded-md bg-ink px-3 py-2.5 font-mono text-caption text-[#f0efec]">{message}</pre>
      <div className="flex gap-2">
        {onRetry && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
            Thử lại
          </button>
        )}
        <button type="button" className="btn btn-secondary btn-sm" onClick={copy}>
          {copied ? "Đã sao chép" : "Sao chép lỗi"}
        </button>
      </div>
    </div>
  );
}

function Settled({ refreshing, children }) {
  return (
    <div className="async-view" aria-busy={refreshing || undefined} data-refreshing={refreshing ? "" : undefined}>
      {children}
    </div>
  );
}

export function AsyncView({ query, loading, empty, errorTitle, children }) {
  if (query.status === "loading" || query.status === "idle") return loading ?? <LoadingBlock />;
  if (query.status === "error") return <ErrorState error={query.error} onRetry={query.reload} title={errorTitle} />;
  if (query.status === "empty") return <Settled refreshing={query.refreshing}>{empty ?? <EmptyState title="Chưa có dữ liệu" />}</Settled>;
  return <Settled refreshing={query.refreshing}>{children(query.data)}</Settled>;
}

export function InsufficientBadge() {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-sm border border-dashed border-ink-secondary bg-surface-page px-1.5 py-0.5 text-tiny font-medium text-ink-secondary">
      ? Không đủ bằng chứng
    </span>
  );
}

export function WarningNote({ title, children, actions }) {
  return (
    <div role="note" className="flex items-start gap-3 rounded-lg border border-warning-text bg-warning-bg p-4">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#8a5a00" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="flex-none">
        <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
        <line x1="12" y1="9" x2="12" y2="13" />
        <line x1="12" y1="17" x2="12.01" y2="17" />
      </svg>
      <div className="flex flex-col gap-2">
        <strong className="text-body font-semibold">{title}</strong>
        {children && <span className="text-data">{children}</span>}
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </div>
  );
}
