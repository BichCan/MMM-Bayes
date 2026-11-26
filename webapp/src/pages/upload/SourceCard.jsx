import { useRef, useState } from "react";
import { datasetsApi } from "../../api/datasets.js";
import { filesApi } from "../../api/files.js";
import { useApi } from "../../hooks/useApi.js";
import ConfirmDialog from "../../components/ui/ConfirmDialog.jsx";
import { formatInt } from "../../lib/format.js";

export default function SourceCard({ projectId, dataset, onChanged }) {
  const files = useApi((o) => filesApi.list(o), [dataset?.file_id], { isEmpty: () => false });
  const inputRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(null);
  const [pendingUpload, setPendingUpload] = useState(null);

  const options = (files.data ?? []).filter((f) => f.read_ok && !/_v\d+\.parquet$/i.test(f.name) && (f.project_id == null || String(f.project_id) === String(projectId)));

  function choose(fileId) {
    if (!fileId || String(fileId) === String(dataset?.file_id)) return;
    if (dataset) setPending(options.find((f) => String(f.id) === String(fileId)) ?? { id: fileId, name: "tệp này" });
    else attach(fileId);
  }

  async function attach(fileId) {
    setPending(null);
    setBusy(true);
    setError("");
    try {
      await datasetsApi.attach({ params: { id: projectId }, body: { file_id: Number(fileId) } });
      onChanged();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function pickUpload(file) {
    if (!file) return;
    if (dataset) setPendingUpload(file);
    else uploadNew(file);
  }

  async function uploadNew(file) {
    setPendingUpload(null);
    setBusy(true);
    setError("");
    try {
      const created = await filesApi.upload({ query: { name: file.name }, body: file });
      await datasetsApi.attach({ params: { id: projectId }, body: { file_id: created.id } });
      onChanged();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card flex flex-wrap items-end gap-4 px-6 py-5">
      <div className="flex min-w-[240px] flex-[2_1_280px] flex-col gap-1">
        <label htmlFor="source-file" className="text-label">Tệp nguồn</label>
        <select id="source-file" className="field" disabled={busy || files.status === "loading"} value={dataset?.file_id ?? ""} onChange={(e) => choose(e.target.value)}>
          {!dataset && <option value="">— Chọn tệp CSV —</option>}
          {options.map((f) => (
            <option key={f.id} value={f.id}>
              {f.name}{f.rows ? `, ${formatInt(f.rows)} hàng, ${f.cols} cột` : ""}
            </option>
          ))}
        </select>
      </div>
      {dataset && (
        <span className="inline-flex items-center gap-1.5 pb-2.5 text-label text-good-text">
          Đã đọc, {dataset.encoding}, phân cách “{dataset.delimiter}”
        </span>
      )}
      <input ref={inputRef} type="file" accept=".csv,text/csv" hidden onChange={(e) => { pickUpload(e.target.files?.[0]); e.target.value = ""; }} />
      <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => inputRef.current?.click()}>
        Tải tệp CSV mới
      </button>
      {error && <p role="alert" className="m-0 basis-full text-data text-critical-text">{error}</p>}
      <ConfirmDialog open={!!pending} title="Đổi tệp nguồn của dự án?" confirmLabel="Đổi tệp" cancelLabel="Giữ tệp hiện tại" onConfirm={() => attach(pending.id)} onCancel={() => setPending(null)}>
        Chuyển sang “{pending?.name}” sẽ <strong>bỏ ánh xạ cột, nhóm kênh và mọi bản sửa dữ liệu</strong> đã làm với tệp hiện tại. Các bước sau phải làm lại. Tệp hiện tại vẫn còn trong trang Tệp dữ liệu.
      </ConfirmDialog>
      <ConfirmDialog open={!!pendingUpload} title="Thay tệp nguồn bằng tệp mới?" confirmLabel="Tải lên và thay" cancelLabel="Giữ tệp hiện tại" onConfirm={() => uploadNew(pendingUpload)} onCancel={() => setPendingUpload(null)}>
        Tải “{pendingUpload?.name}” sẽ <strong>bỏ ánh xạ cột, nhóm kênh và mọi bản sửa dữ liệu</strong> đã làm với tệp hiện tại. Tệp hiện tại vẫn còn trong trang Tệp dữ liệu.
      </ConfirmDialog>
    </section>
  );
}
