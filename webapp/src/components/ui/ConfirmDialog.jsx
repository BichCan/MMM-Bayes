import { useEffect, useRef } from "react";
import { useFocusTrap } from "../../hooks/useFocusTrap.js";

export default function ConfirmDialog({ open, title, children, confirmLabel = "Xóa", busyLabel = "Đang xóa…", cancelLabel = "Hủy", busy = false, error, onConfirm, onCancel }) {
  const cancelRef = useRef(null);
  const boxRef = useRef(null);
  useFocusTrap(boxRef, open);

  useEffect(() => {
    if (!open) return undefined;
    cancelRef.current?.focus();
    const onKey = (e) => e.key === "Escape" && !busy && onCancel();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, busy, onCancel]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && !busy && onCancel()}>
      <div ref={boxRef} role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" className="flex w-full max-w-[420px] flex-col gap-3 rounded-lg border border-line bg-surface-card p-6 shadow-pop">
        <h2 id="confirm-title" className="m-0 text-section-title">{title}</h2>
        <div className="text-body text-ink-secondary">{children}</div>
        {error && (
          <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">
            {error}
          </p>
        )}
        <div className="mt-2 flex justify-end gap-2">
          <button ref={cancelRef} type="button" className="btn btn-secondary" disabled={busy} onClick={onCancel}>
            {cancelLabel}
          </button>
          <button type="button" className="btn btn-danger" disabled={busy} onClick={onConfirm}>
            {busy ? busyLabel : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
