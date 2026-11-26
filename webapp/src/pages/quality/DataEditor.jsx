import { useEffect, useMemo, useRef, useState } from "react";
import { qualityApi } from "../../api/quality.js";
import { useApi } from "../../hooks/useApi.js";
import { useFocusTrap } from "../../hooks/useFocusTrap.js";
import { parseAmount } from "../../lib/format.js";
import { AsyncView } from "../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../components/ui/ConfirmDialog.jsx";

const FILTERS = [
  ["issues", "Chỉ dòng có vấn đề"],
  ["missing", "Chỉ giá trị thiếu"],
  ["outliers", "Chỉ ngoại lai"],
  ["all", "Tất cả dòng"],
];

const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const num = (v) => (v == null ? "" : String(v).replace(".", ","));

export default function DataEditor({ projectId, focus, initialFilter, onClose, onSaved }) {
  const [filter, setFilter] = useState(initialFilter ?? (focus ? "all" : "issues"));
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [focusId, setFocusId] = useState(focus ?? null);
  const [edits, setEdits] = useState({});
  const [deleted, setDeleted] = useState(new Set());
  const [selected, setSelected] = useState(new Set());
  const [editing, setEditing] = useState(null);
  const [target, setTarget] = useState("spend");
  const [fillValue, setFillValue] = useState("");
  const [fillMode, setFillMode] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const dialogRef = useRef(null);
  const focusRef = useRef(null);
  useFocusTrap(dialogRef, true);

  const data = useApi(
    (o) => qualityApi.data({ ...o, params: { id: projectId }, query: { filter, q, page, focus: focusId } }),
    [projectId, filter, q, page, focusId],
    { isEmpty: () => false },
  );

  useEffect(() => {
    if (data.status === "ready" && focusId) {
      setPage(data.data.page);
      focusRef.current?.scrollIntoView({ block: "center" });
    }
  }, [data.status, data.data, focusId]);

  useEffect(() => {
    dialogRef.current?.focus();
  }, []);

  useEffect(() => { setSelected(new Set()); }, [page, filter, q]);

  const invalidCount = Object.values(edits).filter((x) => x.invalid).length;
  const changeCount = Object.values(edits).filter((x) => !x.invalid).length + deleted.size;

  const [askClose, setAskClose] = useState(false);
  const requestClose = () => {
    if (changeCount + invalidCount > 0) setAskClose(true);
    else onClose();
  };
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && !editing && !askClose && requestClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  });
  const rows = data.data?.rows ?? [];
  const cols = data.data?.columns ?? [];
  const spendKeys = cols.filter((c) => c.kind === "spend").map((c) => c.key);

  const setCell = (row, col, raw, before) => {
    const key = `${row.id}:${col}`;
    setEdits((e) => {
      const next = { ...e };
      const text = String(raw).trim();
      const parsed = text === "" ? null : parseAmount(text);
      if (parsed === before) delete next[key];
      else next[key] = { row_id: row.id, col, value: text, before, invalid: Number.isNaN(parsed) };
      return next;
    });
  };

  const targetKeys = target === "spend" ? spendKeys : [target];
  function quick(kind) {
    const stats = data.data?.stats ?? {};
    for (const row of rows.filter((r) => selected.has(r.id))) {
      for (const col of targetKeys) {
        if (kind === "value") setCell(row, col, fillValue, row[col]);
        else if (row[col] == null) setCell(row, col, kind === "zero" ? "0" : String(stats[col]?.[kind] ?? 0), row[col]);
      }
    }
  }

  function onQuickPick(v) {
    if (v === "value") return setFillMode("value");
    setFillMode("");
    if (v) quick(v);
  }

  function toggleDelete() {
    setDeleted((d) => new Set([...d, ...selected]));
    setSelected(new Set());
  }

  async function save() {
    if (invalidCount) return;
    setSaving(true);
    setError("");
    try {
      await qualityApi.patchCells({
        params: { id: projectId },
        body: {
          cells: Object.values(edits).filter((x) => !x.invalid).map(({ row_id, col, value }) => ({ row_id, col, value: value === "" ? null : String(parseAmount(value)) })),
          delete_row_ids: [...deleted],
        },
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  const shown = useMemo(() => rows.filter((r) => !deleted.has(r.id)), [rows, deleted]);
  const total = data.data?.total ?? 0;
  const lastPage = Math.max(1, Math.ceil(total / (data.data?.page_size ?? 50)));

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-4">
      <div ref={dialogRef} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="ed-title" className="flex max-h-[92vh] w-full max-w-[1180px] flex-col overflow-hidden rounded-lg border border-line bg-surface-card shadow-pop">
        <header className="flex items-start justify-between gap-4 border-b border-line px-6 py-4">
          <div className="flex flex-col gap-1">
            <h2 id="ed-title" className="m-0 text-section-title">Sửa dữ liệu thủ công</h2>
            <span className="text-caption text-ink-secondary">Bấm một ô để nhập giá trị, hoặc chọn nhiều dòng rồi dùng hành động nhanh. Thay đổi chỉ được ghi khi bấm “Lưu thay đổi”; tệp gốc giữ nguyên.</span>
          </div>
          <button type="button" className="btn-icon" aria-label="Đóng" onClick={requestClose}>✕</button>
        </header>
        <ConfirmDialog open={askClose} title="Bỏ thay đổi chưa lưu?" confirmLabel="Đóng và bỏ thay đổi" cancelLabel="Tiếp tục sửa" onConfirm={onClose} onCancel={() => setAskClose(false)}>
          Còn {changeCount + invalidCount} thay đổi chưa lưu. Đóng bảng sẽ bỏ các thay đổi này.
        </ConfirmDialog>

        <div className="flex flex-wrap items-end gap-4 px-6 py-3">
          <div className="flex min-w-[220px] flex-col gap-1">
            <label htmlFor="flt" className="text-label">Hiển thị</label>
            <select id="flt" className="field" value={filter} onChange={(e) => { setFilter(e.target.value); setFocusId(null); setPage(1); }}>
              {FILTERS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </div>
          <div className="flex min-w-[160px] flex-col gap-1">
            <label htmlFor="dq" className="text-label">Tìm ngày</label>
            <input id="dq" className="field font-mono" placeholder="dd/mm/yyyy" value={q} onChange={(e) => { setQ(e.target.value); setFocusId(null); setPage(1); }} />
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-4 pb-2 text-caption text-ink-secondary">
            <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm bg-warning-bg ring-1 ring-warning-dot" />Thiếu</span>
            <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm bg-critical-bg ring-1 ring-critical-dot" />Bất thường</span>
            <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm bg-brand-tint ring-1 ring-brand" />Đã sửa (chưa lưu)</span>
          </div>
        </div>

        {selected.size > 0 && (
          <div role="toolbar" aria-label="Hành động cho dòng đã chọn" className="flex flex-wrap items-center gap-2 border-y border-line bg-surface-sunken px-6 py-2">
            <span className="text-label">Đã chọn {selected.size} dòng</span>
            <label htmlFor="tc" className="text-label">Áp dụng cho cột</label>
            <select id="tc" className="field w-auto min-w-[180px]" value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="spend">Mọi cột chi tiêu</option>
              {cols.filter((c) => c.kind !== "date").map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
            <label htmlFor="quick-fill" className="text-label">Điền nhanh</label>
            <select id="quick-fill" className="field w-auto min-h-[32px] min-w-[200px]" value={fillMode} onChange={(e) => onQuickPick(e.target.value)}>
              <option value="">— Chọn cách điền —</option>
              <option value="zero">Điền 0 vào ô trống</option>
              <option value="mean">Điền trung bình vào ô trống</option>
              <option value="median">Điền trung vị vào ô trống</option>
              <option value="value">Điền giá trị…</option>
            </select>
            {fillMode === "value" && (
              <>
                <input aria-label="Giá trị để điền" className="field min-h-[32px] w-28 font-mono" placeholder="giá trị" value={fillValue} onChange={(e) => setFillValue(e.target.value)} />
                <button type="button" className="btn btn-secondary btn-sm" disabled={fillValue === ""} onClick={() => quick("value")}>Áp dụng</button>
              </>
            )}
            <button type="button" className="btn btn-danger btn-sm" onClick={toggleDelete}>Xóa {selected.size} dòng</button>
          </div>
        )}

        <div className="min-h-[240px] flex-1 overflow-auto px-2">
          <AsyncView query={data} errorTitle="Không tải được bảng dữ liệu">
            {() => (
              <table className="w-full min-w-[960px] border-collapse">
                <thead className="sticky top-0 z-10">
                  <tr>
                    <th className="th w-10">
                      <label className="sr-only" htmlFor="sel-all">Chọn tất cả</label>
                      <input id="sel-all" type="checkbox" className="m-0 h-4 w-4 accent-brand" checked={shown.length > 0 && shown.every((r) => selected.has(r.id))} onChange={(e) => setSelected(e.target.checked ? new Set(shown.map((r) => r.id)) : new Set())} />
                    </th>
                    {cols.map((c) => <th key={c.key} className="th">{c.label}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.id} ref={String(r.id) === String(focusId) ? focusRef : null} className={selected.has(r.id) ? "bg-brand-tint/40" : String(r.id) === String(focusId) ? "bg-warning-bg" : ""}>
                      <td className="td">
                        <label className="sr-only" htmlFor={`sel-${r.id}`}>Chọn {dmy(r.date)}</label>
                        <input id={`sel-${r.id}`} type="checkbox" className="m-0 h-4 w-4 accent-brand" checked={selected.has(r.id)} onChange={(e) => setSelected((s) => { const n = new Set(s); e.target.checked ? n.add(r.id) : n.delete(r.id); return n; })} />
                      </td>
                      {cols.map((c) => {
                        if (c.kind === "date") {
                          return (
                            <td key={c.key} className="td font-mono">
                              {dmy(r.date)}
                              {r.flags.structural && <span className="ml-1 text-caption text-critical-text">ngày trùng / lỗi</span>}
                            </td>
                          );
                        }
                        const key = `${r.id}:${c.key}`;
                        const edit = edits[key];
                        const value = edit ? edit.value : r[c.key];
                        const isEditing = editing === key;
                        const neg = typeof r[c.key] === "number" && (r[c.key] < 0 || (c.kind === "revenue" && r[c.key] <= 0));
                        const cls = edit?.invalid ? "bg-critical-bg text-critical-text ring-2 ring-inset ring-critical-dot" : edit ? "bg-brand-tint" : r[c.key] == null ? "bg-warning-bg text-ink-muted" : neg || (r.flags.outlier && typeof r[c.key] === "number" && r[c.key] > 5000) ? "bg-critical-bg text-critical-text" : "";
                        return (
                          <td key={c.key} className={`td p-0 font-mono ${cls}`}>
                            {isEditing ? (
                              <input
                                // eslint-disable-next-line jsx-a11y/no-autofocus
                                autoFocus
                                aria-label={`${c.label} ngày ${dmy(r.date)}`}
                                className="w-full border-0 bg-white px-3 py-2.5 font-mono outline outline-2 outline-brand"
                                defaultValue={edit?.invalid ? value : num(value)}
                                onBlur={(e) => { setCell(r, c.key, e.target.value, r[c.key]); setEditing(null); }}
                                aria-invalid={edit?.invalid || undefined}
                                onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); setEditing(null); } }}
                              />
                            ) : (
                              <button type="button" className="block w-full cursor-text border-0 bg-transparent px-3 py-2.5 text-left font-mono text-body" onClick={() => setEditing(key)}>
                                {edit?.invalid ? `✕ ${value}` : value == null || value === "" ? "trống" : neg ? `▲ ${num(value)}` : num(value)}
                              </button>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                  {shown.length === 0 && (
                    <tr><td colSpan={cols.length + 1} className="td py-8 text-center text-ink-muted">Không có dòng nào khớp bộ lọc.</td></tr>
                  )}
                </tbody>
              </table>
            )}
          </AsyncView>
        </div>

        <footer className="flex flex-wrap items-center gap-3 border-t border-line px-6 py-3">
          <span className="text-caption text-ink-secondary">
            {total} dòng, trang {data.data?.page ?? page} / {lastPage}
          </span>
          <button type="button" className="btn btn-secondary btn-sm" disabled={page <= 1} onClick={() => { setFocusId(null); setPage((p) => p - 1); }}>Trang trước</button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={page >= lastPage} onClick={() => { setFocusId(null); setPage((p) => p + 1); }}>Trang sau</button>
          <span className="ml-3 text-label">{changeCount} thay đổi <span className="text-caption font-normal text-ink-muted">chưa lưu</span></span>
          {invalidCount > 0 && <span role="alert" className="text-caption text-critical-text">{invalidCount} ô không phải số (viền đỏ). Sửa hoặc hoàn tác trước khi lưu.</span>}
          <button type="button" className="btn btn-secondary btn-sm" disabled={!changeCount} onClick={() => { setEdits({}); setDeleted(new Set()); }}>Hoàn tác tất cả</button>
          {error && <span role="alert" className="text-caption text-critical-text">{error}</span>}
          <span className="ml-auto flex gap-2">
            <button type="button" className="btn btn-secondary" onClick={requestClose}>Hủy</button>
            <button type="button" className="btn btn-primary" disabled={!changeCount || saving || invalidCount > 0} onClick={save}>{saving ? "Đang lưu…" : "Lưu thay đổi"}</button>
          </span>
        </footer>
      </div>
    </div>
  );
}
