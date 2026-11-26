import { useState } from "react";
import { adminApi } from "../../../api/admin.js";
import { icons } from "../../../components/layout/Icons.jsx";
import { AsyncView, EmptyState, TableSkeleton } from "../../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../../components/ui/ConfirmDialog.jsx";
import { useApi } from "../../../hooks/useApi.js";
import { formatInt, formatNumber } from "../../../lib/format.js";
import { ActionMessage, AdminHeader, GuardedButton } from "../ui.jsx";
import SamplerForm from "./SamplerForm.jsx";

const bodyOf = (p, patch) => ({
  name: p.name, chains: p.chains, warmup: p.warmup, draws: p.draws, target_accept: p.target_accept,
  cores: p.cores, compile_mode: p.compile_mode, is_default: p.is_default, ...patch,
});

function SamplerTable({ rows, busy, onDefault, onEdit, onDelete }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[900px] border-collapse">
        <thead>
          <tr>
            <th className="th pl-6">Bộ cấu hình</th><th className="th text-right">Chain</th><th className="th text-right">Warmup</th><th className="th text-right">Draws</th>
            <th className="th text-right">target_accept</th><th className="th">Cores</th><th className="th">Biên dịch</th><th className="th pr-6 text-right">Thao tác</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.id}>
              <td className="td pl-6">
                <div className="flex flex-col">
                  <span className="font-medium">{p.name}{p.is_default && <span className="tag ml-2">Mặc định</span>}</span>
                  <span className="font-mono text-caption text-ink-secondary">{p.code}</span>
                </div>
              </td>
              <td className="td text-right font-mono">{formatInt(p.chains)}</td>
              <td className="td text-right font-mono">{formatInt(p.warmup)}</td>
              <td className="td text-right font-mono">{formatInt(p.draws)}</td>
              <td className="td text-right font-mono">{formatNumber(p.target_accept, { max: 3 })}</td>
              <td className="td font-mono">{p.cores === "auto" ? "Tự động" : p.cores}</td>
              <td className="td text-data">{p.compile_mode || "Mặc định"}</td>
              <td className="td pr-6">
                <div className="flex items-center justify-end gap-1">
                  {!p.is_default && <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => onDefault(p)}>Đặt mặc định</button>}
                  <button type="button" className="btn-icon" title="Sửa" aria-label={`Sửa ${p.name}`} onClick={() => onEdit(p)}>{icons.pencil}</button>
                  <GuardedButton className="btn-icon" disabledReason={p.is_default ? "Bộ mặc định không xóa được" : ""} onClick={() => onDelete(p)}>{icons.trash}<span className="sr-only">Xóa {p.name}</span></GuardedButton>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function SamplerPage() {
  const list = useApi((o) => adminApi.samplers.list(o), []);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [message, setMessage] = useState(null);

  async function makeDefault(p) {
    setBusy(true);
    setMessage(null);
    try {
      await adminApi.samplers.update({ params: { id: p.id }, body: bodyOf(p, { is_default: true }) });
      setMessage({ type: "ok", text: `${p.name} là bộ mặc định mới.` });
      list.reload();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setDeleteError("");
    try {
      await adminApi.samplers.remove({ params: { id: deleting.id } });
      setMessage({ type: "ok", text: `Đã xóa bộ ${deleting.code}.` });
      setDeleting(null);
      list.reload();
    } catch (err) {
      setDeleteError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <AdminHeader title="Lấy mẫu" description="Bộ cấu hình sampler cho các lần fit mới. Lần fit đã xác nhận giữ nguyên bộ đã chụp vào cấu hình." />
      <section className="card flex flex-col p-0 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 pb-3 pt-5">
          <h2 className="m-0 text-section-title">Bộ cấu hình</h2>
          <div className="flex flex-wrap items-center gap-2">
            <ActionMessage message={message} />
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setEditing({ profile: null })}>{icons.plus}Thêm bộ cấu hình</button>
          </div>
        </div>
        <AsyncView query={list} loading={<div className="px-6"><TableSkeleton rows={3} /></div>} errorTitle="Không tải được bộ cấu hình"
          empty={<EmptyState title="Chưa có bộ cấu hình" description="Thêm ít nhất một bộ và đặt làm mặc định." />}>
          {(rows) => <SamplerTable rows={rows} busy={busy} onDefault={makeDefault} onEdit={(p) => setEditing({ profile: p })} onDelete={(p) => { setDeleteError(""); setDeleting(p); }} />}
        </AsyncView>
      </section>
      {editing && (
        <SamplerForm key={editing.profile?.id ?? "new"} profile={editing.profile} onClose={() => setEditing(null)}
          onSaved={(text) => { setEditing(null); setMessage({ type: "ok", text }); list.reload(); }} />
      )}
      <ConfirmDialog open={!!deleting} title={`Xóa bộ ${deleting?.name ?? ""}?`} busy={busy} error={deleteError} onConfirm={remove} onCancel={() => !busy && setDeleting(null)}>
        Các lần fit đã chạy vẫn giữ cấu hình đã chụp; bộ này không còn chọn được cho lần fit mới.
      </ConfirmDialog>
    </>
  );
}
