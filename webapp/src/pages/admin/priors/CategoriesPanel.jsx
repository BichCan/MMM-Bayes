import { useState } from "react";
import { adminApi } from "../../../api/admin.js";
import { icons } from "../../../components/layout/Icons.jsx";
import { AsyncView, EmptyState, TableSkeleton } from "../../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../../components/ui/ConfirmDialog.jsx";
import { formatInt } from "../../../lib/format.js";
import { Field, FormDialog, GuardedButton } from "../ui.jsx";

const CODE_PATTERN = /^[a-z0-9_.-]+$/;

function CategoryForm({ category, onClose, onSaved }) {
  const isCreate = !category?.id;
  const [form, setForm] = useState({ code: category?.code ?? "", name: category?.name ?? "", description: category?.description ?? "" });
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState({ code: "", general: "" });
  const errors = {
    code: isCreate && (!form.code.trim() ? "Nhập mã phân loại." : !CODE_PATTERN.test(form.code.trim()) ? "Chỉ dùng chữ thường không dấu, số và các dấu . _ -" : ""),
    name: !form.name.trim() ? "Nhập tên phân loại." : "",
  };
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit() {
    setTouched(true);
    if (errors.code || errors.name) return;
    setBusy(true);
    setServerError({ code: "", general: "" });
    const body = { name: form.name.trim(), description: form.description.trim() || null };
    try {
      if (isCreate) await adminApi.categories.create({ body: { code: form.code.trim(), ...body } });
      else await adminApi.categories.update({ params: { id: category.id }, body });
      onSaved();
    } catch (err) {
      setServerError(err.status === 409 && isCreate ? { code: err.message, general: "" } : { code: "", general: err.message });
      setBusy(false);
    }
  }

  return (
    <FormDialog open title={isCreate ? "Thêm phân loại" : `Sửa phân loại ${category.code}`} busy={busy} error={serverError.general} onSubmit={submit} onClose={onClose}>
      <Field label="Mã" error={(touched && errors.code) || serverError.code} hint={isCreate ? "Ví dụ roi, adstock; không đổi được sau khi tạo" : undefined}>
        {(id, d) => <input id={id} className="field" value={form.code} disabled={!isCreate} aria-describedby={d} onChange={set("code")} />}
      </Field>
      <Field label="Tên" error={touched && errors.name}>
        {(id, d) => <input id={id} className="field" value={form.name} aria-describedby={d} onChange={set("name")} />}
      </Field>
      <Field label="Mô tả">
        {(id) => <textarea id={id} rows={3} className="field py-2" value={form.description} onChange={set("description")} />}
      </Field>
    </FormDialog>
  );
}

export default function CategoriesPanel({ query, onChanged }) {
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function remove() {
    setBusy(true);
    setError("");
    try {
      await adminApi.categories.remove({ params: { id: deleting.id } });
      setDeleting(null);
      onChanged();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card flex flex-col p-0 pb-5">
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 pb-3 pt-5">
        <div className="flex flex-col gap-0.5">
          <h2 className="m-0 text-section-title">Phân loại prior</h2>
          <span className="text-caption text-ink-secondary">Nhóm prior theo vai trò trong mô hình: ROI, adstock, bão hòa, nền, nhiễu.</span>
        </div>
        <button type="button" className="btn btn-primary btn-sm" onClick={() => setEditing({})}>{icons.plus}Thêm phân loại</button>
      </div>
      <AsyncView query={query} loading={<div className="px-6"><TableSkeleton rows={5} /></div>} errorTitle="Không tải được phân loại"
        empty={<EmptyState title="Chưa có phân loại" description="Thêm phân loại trước khi tạo prior." />}>
        {(rows) => (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse">
              <thead>
                <tr><th className="th pl-6">Mã</th><th className="th">Tên</th><th className="th">Mô tả</th><th className="th text-right">Số prior</th><th className="th pr-6 text-right">Thao tác</th></tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id}>
                    <td className="td pl-6 font-mono text-data">{c.code}</td>
                    <td className="td font-medium">{c.name}</td>
                    <td className="td text-data text-ink-secondary">{c.description}</td>
                    <td className="td text-right font-mono">{formatInt(c.prior_count)}</td>
                    <td className="td pr-6">
                      <div className="flex justify-end gap-1">
                        <button type="button" className="btn-icon" aria-label={`Sửa ${c.name}`} title="Sửa" onClick={() => setEditing(c)}>{icons.pencil}</button>
                        <GuardedButton className="btn-icon" disabledReason={c.prior_count > 0 ? `Còn ${c.prior_count} prior thuộc loại này` : ""} onClick={() => { setError(""); setDeleting(c); }}>
                          {icons.trash}<span className="sr-only">Xóa {c.name}</span>
                        </GuardedButton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AsyncView>
      {editing && <CategoryForm category={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged(); }} />}
      <ConfirmDialog open={!!deleting} title={`Xóa phân loại ${deleting?.name ?? ""}?`} busy={busy} error={error} onConfirm={remove} onCancel={() => !busy && setDeleting(null)}>
        Phân loại chỉ xóa được khi không còn prior nào thuộc loại này.
      </ConfirmDialog>
    </section>
  );
}
