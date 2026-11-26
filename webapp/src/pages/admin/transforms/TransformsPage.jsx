import { useState } from "react";
import { TRANSFORM_KINDS, adminApi } from "../../../api/admin.js";
import { icons } from "../../../components/layout/Icons.jsx";
import { AsyncView, TableSkeleton, WarningNote } from "../../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../../components/ui/ConfirmDialog.jsx";
import { useApi } from "../../../hooks/useApi.js";
import { formatInt } from "../../../lib/format.js";
import { ActionMessage, AdminHeader, GuardedButton, distributionText } from "../ui.jsx";
import TransformForm from "./TransformForm.jsx";

const PRIOR_PICKER_QUERY = { page: 1, page_size: 200 };

const putBody = (t, patch) => ({
  name: t.name, formula: t.formula, description: t.description,
  params: t.params.map((p) => ({ name: p.name, label: p.label, prior_id: p.prior?.id ?? null })),
  is_enabled: t.is_enabled, is_default: t.is_default, sort_order: t.sort_order, ...patch,
});

function ParamList({ params }) {
  if (!params.length) return <span className="text-ink-muted">Không có</span>;
  return (
    <ul className="m-0 flex list-none flex-col gap-1 p-0">
      {params.map((p) => (
        <li key={p.name} className="flex flex-col">
          <span><span className="font-mono">{p.name}</span>{p.label && p.label !== p.name && <span className="text-ink-secondary">, {p.label}</span>}</span>
          {p.prior
            ? <span className="font-mono text-caption text-ink-secondary">{distributionText(p.prior.distribution, p.prior.params)}</span>
            : <span className="text-caption text-warning-text">Chưa gán prior</span>}
        </li>
      ))}
    </ul>
  );
}

function TransformRow({ t, busy, onToggle, onDefault, onEdit, onDelete }) {
  const deleteReason = t.is_default ? "Hàm mặc định không xóa được" : t.usage_count > 0 ? `${t.usage_count} dự án đang dùng` : "";
  return (
    <tr>
      <td className="td pl-6 text-right font-mono">{t.sort_order}</td>
      <td className="td">
        <div className="flex flex-col">
          <span className="font-medium">{t.name}{t.is_default && <span className="tag ml-2">Mặc định</span>}</span>
          <span className="font-mono text-caption text-ink-secondary">{t.code}</span>
          {!t.in_engine && <span className="inline-flex items-center gap-1 text-caption text-critical-text">{icons.warning}Không còn trong engine</span>}
        </div>
      </td>
      <td className="td max-w-[260px] font-mono text-data [overflow-wrap:anywhere]">{t.formula || <span className="text-ink-muted">Không có</span>}</td>
      <td className="td text-data"><ParamList params={t.params} /></td>
      <td className="td">
        <label className="inline-flex cursor-pointer items-center gap-2 text-label">
          <input type="checkbox" className="accent-brand" checked={t.is_enabled} disabled={busy} onChange={() => onToggle(t)} />
          {t.is_enabled ? "Đang bật" : "Đang tắt"}
        </label>
      </td>
      <td className="td text-right font-mono">{formatInt(t.usage_count)}</td>
      <td className="td pr-6">
        <div className="flex items-center justify-end gap-1">
          {!t.is_default && <button type="button" className="btn btn-secondary btn-sm" disabled={busy || !t.is_enabled} title={t.is_enabled ? undefined : "Bật hàm trước khi đặt mặc định"} onClick={() => onDefault(t)}>Đặt mặc định</button>}
          <button type="button" className="btn-icon" title="Sửa" aria-label={`Sửa ${t.name}`} onClick={() => onEdit(t)}>{icons.pencil}</button>
          <GuardedButton className="btn-icon" disabledReason={deleteReason} onClick={() => onDelete(t)}>{icons.trash}<span className="sr-only">Xóa {t.name}</span></GuardedButton>
        </div>
      </td>
    </tr>
  );
}

function KindSection({ kind, items, ...handlers }) {
  return (
    <section className="card flex flex-col p-0 pb-3">
      <h2 className="m-0 px-6 pb-2 pt-5 text-section-title">{TRANSFORM_KINDS[kind] ?? kind}</h2>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] border-collapse">
          <thead>
            <tr>
              <th className="th pl-6 text-right">Thứ tự</th><th className="th">Hàm</th><th className="th">Công thức</th><th className="th">Tham số và prior</th>
              <th className="th">Cho người dùng chọn</th><th className="th text-right">Dự án dùng</th><th className="th pr-6 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={7} className="td pl-6 text-ink-muted">Chưa có hàm nào trong nhóm này.</td></tr>}
            {items.map((t) => <TransformRow key={t.id} t={t} {...handlers} />)}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function AvailableSection({ items, onAdd }) {
  return (
    <section className="card flex flex-col gap-3">
      <div className="flex flex-col gap-0.5">
        <h2 className="m-0 text-section-title">Có trong engine nhưng chưa có trong danh mục</h2>
        <span className="text-caption text-ink-secondary">Hàm mới phải được code và đăng ký trong engine trước (src/pipeline/modeling); sau đó mới hiện ở đây để thêm vào danh mục.</span>
      </div>
      {items.length === 0 ? <span className="text-data text-ink-muted">Mọi hàm trong engine đều đã có trong danh mục.</span> : (
        <table className="w-full border-collapse">
          <thead><tr><th className="th pl-0">Nhóm</th><th className="th">Mã</th><th className="th">Tham số</th><th className="th pr-0 text-right">Thao tác</th></tr></thead>
          <tbody>
            {items.map((e) => (
              <tr key={`${e.kind}-${e.code}`}>
                <td className="td pl-0">{TRANSFORM_KINDS[e.kind] ?? e.kind}</td>
                <td className="td font-mono text-data">{e.code}</td>
                <td className="td font-mono text-data">{e.params.join(", ") || "Không có"}</td>
                <td className="td pr-0 text-right"><button type="button" className="btn btn-secondary btn-sm" onClick={() => onAdd(e)}>{icons.plus}Thêm</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export default function TransformsPage() {
  const list = useApi((o) => adminApi.transforms.list(o), [], { isEmpty: () => false });
  const priors = useApi((o) => adminApi.priors.list({ ...o, query: PRIOR_PICKER_QUERY }), [], { isEmpty: () => false });
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [message, setMessage] = useState(null);

  async function quickUpdate(t, patch, okText) {
    setBusy(true);
    setMessage(null);
    try {
      await adminApi.transforms.update({ params: { id: t.id }, body: putBody(t, patch) });
      setMessage({ type: "ok", text: okText });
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
      await adminApi.transforms.remove({ params: { id: deleting.id } });
      setDeleting(null);
      setMessage({ type: "ok", text: `Đã xóa hàm ${deleting.code}.` });
      list.reload();
    } catch (err) {
      setDeleteError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const handlers = {
    busy,
    onToggle: (t) => quickUpdate(t, { is_enabled: !t.is_enabled }, t.is_enabled ? `Đã tắt ${t.name}.` : `Đã bật ${t.name}.`),
    onDefault: (t) => quickUpdate(t, { is_default: true }, `${t.name} là mặc định mới.`),
    onEdit: (t) => setEditing({ transform: t }),
    onDelete: (t) => { setDeleteError(""); setDeleting(t); },
  };

  return (
    <>
      <AdminHeader title="Hàm biến đổi" description="Chỉ hàm đang bật mới hiện cho người dùng chọn ở Bước 3. Mỗi nhóm phải có ít nhất một hàm bật và đúng một hàm mặc định." actions={<ActionMessage message={message} />} />
      {priors.status === "error" && <WarningNote title="Không tải được danh mục prior">{priors.error.message} Vẫn xem được bảng, nhưng chưa gán prior được.</WarningNote>}
      <AsyncView query={list} loading={<div className="card"><TableSkeleton rows={4} /></div>} errorTitle="Không tải được hàm biến đổi">
        {(data) => (
          <>
            {Object.keys(TRANSFORM_KINDS).map((kind) => <KindSection key={kind} kind={kind} items={data.items.filter((t) => t.kind === kind)} {...handlers} />)}
            <AvailableSection items={data.available_in_engine ?? []} onAdd={(e) => setEditing({ engineItem: e })} />
          </>
        )}
      </AsyncView>
      {editing && (
        <TransformForm key={editing.transform?.id ?? `${editing.engineItem.kind}-${editing.engineItem.code}`} transform={editing.transform} engineItem={editing.engineItem}
          priors={priors.data?.items ?? []} onClose={() => setEditing(null)}
          onSaved={(text) => { setEditing(null); setMessage({ type: "ok", text }); list.reload(); priors.reload(); }} />
      )}
      <ConfirmDialog open={!!deleting} title={`Xóa hàm ${deleting?.name ?? ""}?`} busy={busy} error={deleteError} onConfirm={remove} onCancel={() => !busy && setDeleting(null)}>
        Hàm bị bỏ khỏi danh mục và không còn hiện ở Bước 3. Nếu chỉ muốn ẩn tạm thời, hãy tắt hàm thay vì xóa.
      </ConfirmDialog>
    </>
  );
}
