import { useEffect, useRef, useState } from "react";
import { projectsApi } from "../../api/projects.js";
import { useFocusTrap } from "../../hooks/useFocusTrap.js";
import { emit } from "../../lib/bus.js";

const MAX_NAME = 255;

export default function RenameProjectDialog({ project, onClose, onSaved }) {
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const boxRef = useRef(null);
  const inputRef = useRef(null);
  const open = !!project;
  useFocusTrap(boxRef, open);

  useEffect(() => {
    if (!open) return undefined;
    setName(project.name);
    setError("");
    setBusy(false);
    inputRef.current?.select();
    return undefined;
  }, [open, project]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && !busy && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, busy, onClose]);

  if (!open) return null;

  async function submit(e) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return setError("Tên dự án không được để trống.");
    if (trimmed.length > MAX_NAME) return setError(`Tên dự án dài quá ${MAX_NAME} ký tự.`);
    setBusy(true);
    setError("");
    try {
      const saved = await projectsApi.update({ params: { id: project.id }, body: { name: trimmed } });
      emit("project");
      onSaved?.(saved);
      onClose();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <form ref={boxRef} role="dialog" aria-modal="true" aria-labelledby="rename-title" noValidate onSubmit={submit}
        className="flex w-full max-w-[420px] flex-col gap-3 rounded-lg border border-line bg-surface-card p-6 shadow-pop">
        <h2 id="rename-title" className="m-0 text-section-title">Đổi tên dự án</h2>
        <div className="flex flex-col gap-1">
          <label htmlFor="rename-name" className="text-label">Tên dự án</label>
          <input ref={inputRef} id="rename-name" className="field" value={name} maxLength={MAX_NAME + 50}
            aria-invalid={!!error || undefined} aria-describedby={error ? "rename-error" : undefined}
            onChange={(e) => setName(e.target.value)} />
          {error && <p id="rename-error" role="alert" className="m-0 text-data text-critical-text">{error}</p>}
        </div>
        <div className="mt-2 flex justify-end gap-2">
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={onClose}>Hủy</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Đang lưu…" : "Lưu"}</button>
        </div>
      </form>
    </div>
  );
}
