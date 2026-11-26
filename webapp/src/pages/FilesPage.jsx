import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import AppShell, { PageHeader } from "../components/layout/AppShell.jsx";
import { icons } from "../components/layout/Icons.jsx";
import { AsyncView, EmptyState, TableSkeleton, WarningNote } from "../components/ui/AsyncState.jsx";
import ConfirmDialog from "../components/ui/ConfirmDialog.jsx";
import { filesApi } from "../api/files.js";
import { projectsApi } from "../api/projects.js";
import { useApi } from "../hooks/useApi.js";
import { saveBlob } from "../lib/download.js";
import { formatBytes, formatInt, formatMonthRange, relativeTime } from "../lib/format.js";

const MAX_UPLOAD_BYTES = 50 * 1024 ** 2;

function UploadZone({ onUploaded }) {
  const inputRef = useRef(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function upload(file) {
    if (!file) return;
    if (!/\.csv$/i.test(file.name)) return setError("Chỉ nhận tệp .csv.");
    if (file.size > MAX_UPLOAD_BYTES) return setError(`Tệp lớn hơn ${MAX_UPLOAD_BYTES / 1024 ** 2} MB.`);
    setBusy(true);
    setError("");
    try {
      await filesApi.upload({ query: { name: file.name }, body: file });
      onUploaded();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className={`card flex flex-wrap items-center gap-4 border-[1.5px] border-dashed px-6 py-5 ${over ? "border-brand bg-brand-tint" : "border-line-strong bg-surface-sunken"}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files?.[0]); }}
    >
      <span className="text-ink-secondary">{icons.upload}</span>
      <div className="flex min-w-[260px] flex-[1_1_300px] flex-col">
        <span className="text-body font-medium">Kéo thả tệp CSV vào đây</span>
        <span className="text-caption text-ink-secondary">Mỗi hàng: một ngày của một doanh nghiệp. Tệp được đọc thử ngay sau khi tải.</span>
        {error && <span role="alert" className="mt-1 text-caption text-critical-text">{error}</span>}
      </div>
      <input ref={inputRef} type="file" accept=".csv,text/csv" hidden onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
      <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => inputRef.current?.click()}>
        {busy ? "Đang tải…" : "Chọn tệp"}
      </button>
    </section>
  );
}

function ReadStatus({ file }) {
  if (file.read_ok) {
    return <span className="inline-flex items-center gap-1.5 text-label text-good-text">{icons.check}Đọc được</span>;
  }
  return (
    <div>
      <span className="inline-flex items-center gap-1.5 text-label text-critical-text">{icons.error}Không đọc được</span>
      <div className="text-caption text-critical-text">{file.read_error}</div>
    </div>
  );
}

export default function FilesPage() {
  const [filters, setFilters] = useState({ q: "", project: "" });
  const list = useApi((o) => filesApi.list({ ...o, query: filters }), [filters.q, filters.project], { isEmpty: (d) => d.length === 0 });
  const projects = useApi((o) => projectsApi.list(o), []);
  const [toDelete, setToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [notice, setNotice] = useState("");
  const [downloadingId, setDownloadingId] = useState(null);

  const filtered = filters.q || filters.project;

  async function confirmDelete() {
    setDeleting(true);
    setDeleteError("");
    try {
      await filesApi.remove({ params: { id: toDelete.id } });
      setToDelete(null);
      list.reload();
    } catch (err) {
      setDeleteError(err.message);
    } finally {
      setDeleting(false);
    }
  }

  async function download(file) {
    setDownloadingId(file.id);
    setNotice("");
    try {
      const { blob, filename } = await filesApi.download({ params: { id: file.id } });
      saveBlob(blob, filename || file.name);
    } catch (err) {
      setNotice(`Không tải xuống được ${file.name}: ${err.message}`);
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <AppShell crumbs={[{ label: "Tệp dữ liệu" }]}>
      <PageHeader title="Tệp dữ liệu" description="Tệp CSV gốc được lưu nguyên vẹn; mọi ánh xạ và xử lý nằm trong dự án." />
      <UploadZone onUploaded={list.reload} />
      {notice && <WarningNote title={notice} />}

      <section className="card flex flex-col p-0">
        <div className="flex flex-wrap items-end gap-3 px-6 pb-4 pt-5">
          <div className="flex flex-[2_1_240px] flex-col gap-1">
            <label htmlFor="fq" className="text-label">Tìm</label>
            <input id="fq" type="search" className="field" placeholder="Tên tệp…" value={filters.q} onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))} />
          </div>
          <div className="flex flex-[1_1_200px] flex-col gap-1">
            <label htmlFor="fp" className="text-label">Dự án</label>
            <select id="fp" className="field" value={filters.project} onChange={(e) => setFilters((f) => ({ ...f, project: e.target.value }))}>
              <option value="">Tất cả dự án</option>
              {projects.data?.items.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
        </div>

        <div className="pb-5">
          <AsyncView loading={<TableSkeleton rows={6} />}
            query={list}
            empty={
              <EmptyState
                title={filtered ? "Không có tệp khớp bộ lọc" : "Chưa có tệp dữ liệu"}
                description={filtered ? "Thử bỏ bớt bộ lọc hoặc đổi từ khóa tìm." : "Kéo thả một tệp CSV vào khung phía trên."}
              />
            }
          >
            {(rows) => (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[960px] border-collapse">
                  <thead>
                    <tr>
                      <th className="th pl-6">Tên tệp</th>
                      <th className="th">Dự án sử dụng</th>
                      <th className="th text-right">Kích thước</th>
                      <th className="th text-right">Hàng × cột</th>
                      <th className="th">Khoảng ngày</th>
                      <th className="th">Tình trạng đọc</th>
                      <th className="th pr-6 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((f) => (
                      <tr key={f.id}>
                        <td className="td pl-6 font-mono text-data">
                          {f.name}
                          <div className="font-sans text-caption text-ink-muted">tải lên {relativeTime(f.uploaded_at)}</div>
                        </td>
                        <td className="td">
                          {f.project_name ? <Link to={`/projects/${f.project_id}/upload`}>{f.project_name}</Link> : <span className="text-caption text-ink-muted">Chưa dùng trong dự án nào</span>}
                        </td>
                        <td className="td text-right font-mono">{formatBytes(f.size_bytes)}</td>
                        <td className={`td text-right font-mono ${f.rows == null ? "text-ink-muted" : ""}`}>
                          {f.rows == null ? "—" : `${formatInt(f.rows)} × ${f.cols}`}
                        </td>
                        <td className="td font-mono text-data">{formatMonthRange(f.date_from, f.date_to)}</td>
                        <td className="td"><ReadStatus file={f} /></td>
                        <td className="td whitespace-nowrap pr-6 text-right">
                          {f.read_ok && (
                            <button type="button" className="btn-icon" aria-label={`Tải xuống ${f.name}`} aria-busy={downloadingId === f.id || undefined} disabled={downloadingId === f.id} onClick={() => download(f)}>
                              {icons.download}
                            </button>
                          )}
                          <button type="button" className="btn-icon" aria-label={`Xóa tệp ${f.name}`} onClick={() => { setDeleteError(""); setToDelete(f); }}>
                            {icons.trash}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </AsyncView>
        </div>
      </section>

      <ConfirmDialog
        open={!!toDelete}
        title="Xóa tệp?"
        busy={deleting}
        error={deleteError}
        confirmLabel="Xóa tệp"
        onConfirm={confirmDelete}
        onCancel={() => setToDelete(null)}
      >
        Tệp <strong className="font-mono font-semibold text-ink">{toDelete?.name}</strong> sẽ bị xóa khỏi máy này.
      </ConfirmDialog>
    </AppShell>
  );
}
