import { useState } from "react";
import { TRANSFORM_KINDS, adminApi } from "../../../api/admin.js";
import { Field, FormDialog, distributionText } from "../ui.jsx";

function PriorSelect({ id, describedBy, priors, target, paramName, value, onChange }) {
  const visible = priors.filter((p) => p.status !== "archived" || String(p.id) === String(value));
  const matches = visible.filter((p) => p.target === target || p.target?.endsWith(`.${paramName}`));
  const others = visible.filter((p) => !matches.includes(p));
  const option = (p) => (
    <option key={p.id} value={p.id}>
      {p.name} ({distributionText(p.distribution, p.params)}){p.status !== "active" ? `, ${p.status === "draft" ? "nháp" : "lưu trữ"}` : ""}
    </option>
  );
  return (
    <select id={id} className="field" value={value ?? ""} aria-describedby={describedBy} onChange={(e) => onChange(e.target.value)}>
      <option value="">Chưa gán prior</option>
      {matches.length > 0 && <optgroup label={`Khớp tham số ${target}`}>{matches.map(option)}</optgroup>}
      {others.length > 0 && <optgroup label="Prior khác">{others.map(option)}</optgroup>}
    </select>
  );
}

function initialForm(transform, engineItem) {
  if (transform) {
    return {
      name: transform.name, formula: transform.formula ?? "", description: transform.description ?? "",
      params: transform.params.map((p) => ({ name: p.name, label: p.label ?? p.name, prior_id: p.prior?.id ? String(p.prior.id) : "" })),
      is_enabled: transform.is_enabled, is_default: transform.is_default, sort_order: String(transform.sort_order ?? 1),
    };
  }
  return {
    name: engineItem.code.charAt(0).toUpperCase() + engineItem.code.slice(1), formula: "", description: "",
    params: engineItem.params.map((name) => ({ name, label: name, prior_id: "" })),
  };
}

function validate(form, isCreate) {
  const errors = {};
  if (!form.name.trim()) errors.name = "Nhập tên hiển thị.";
  if (!isCreate && !(Number.isInteger(Number(form.sort_order)) && Number(form.sort_order) >= 0)) errors.sort_order = "Thứ tự là số nguyên không âm.";
  form.params.forEach((p, i) => { if (!p.label.trim()) errors[`label:${i}`] = "Nhập nhãn."; });
  return errors;
}

function ParamRows({ form, kind, code, priors, errors, setParam }) {
  return (
    <fieldset className="m-0 flex flex-col gap-3 rounded-md border border-line p-3">
      <legend className="px-1 text-label">Tham số và prior</legend>
      {form.params.length === 0 && <span className="text-caption text-ink-muted">Hàm này không có tham số.</span>}
      {form.params.map((p, i) => (
        <div key={p.name} className="grid grid-cols-1 gap-3 sm:grid-cols-[110px_minmax(0,1fr)_minmax(0,1.6fr)] sm:items-start">
          <span className="pt-7 font-mono text-data">{p.name}</span>
          <Field label="Nhãn" error={errors[`label:${i}`]}>
            {(id, d) => <input id={id} className="field" value={p.label} aria-describedby={d} onChange={(e) => setParam(i, { label: e.target.value })} />}
          </Field>
          <Field label="Prior">
            {(id, d) => <PriorSelect id={id} describedBy={d} priors={priors} target={`${kind}.${code}.${p.name}`} paramName={p.name} value={p.prior_id} onChange={(v) => setParam(i, { prior_id: v })} />}
          </Field>
        </div>
      ))}
    </fieldset>
  );
}

export default function TransformForm({ transform, engineItem, priors, onClose, onSaved }) {
  const isCreate = !transform;
  const kind = transform?.kind ?? engineItem.kind;
  const code = transform?.code ?? engineItem.code;
  const [form, setForm] = useState(() => initialForm(transform, engineItem));
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const errors = validate(form, isCreate);
  const shown = touched ? errors : {};
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));
  const setParam = (i, patch) => setForm((f) => ({ ...f, params: f.params.map((p, j) => (j === i ? { ...p, ...patch } : p)) }));

  async function submit() {
    setTouched(true);
    if (Object.keys(errors).length) return;
    setBusy(true);
    setError("");
    const params = form.params.map((p) => ({ name: p.name, label: p.label.trim(), prior_id: p.prior_id ? Number(p.prior_id) : null }));
    const common = { name: form.name.trim(), formula: form.formula.trim() || null, description: form.description.trim() || null, params };
    try {
      if (isCreate) await adminApi.transforms.create({ body: { kind, code, ...common } });
      else await adminApi.transforms.update({ params: { id: transform.id }, body: { ...common, is_enabled: form.is_enabled, is_default: form.is_default, sort_order: Number(form.sort_order) } });
      onSaved(isCreate ? `Đã thêm hàm ${code}.` : `Đã lưu hàm ${code}.`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <FormDialog open wide title={isCreate ? `Thêm hàm ${TRANSFORM_KINDS[kind] ?? kind} "${code}"` : `Sửa hàm ${transform.name}`} busy={busy} error={error} onSubmit={submit} onClose={onClose}
      description={`Mã ${code} trong engine. Công thức tính do engine quyết định; thay đổi ở đây chỉ áp dụng cho lần fit mới.`}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label="Tên hiển thị" error={shown.name} hint="Tên người dùng thấy ở Bước 3">
          {(id, d) => <input id={id} className="field" value={form.name} aria-describedby={d} onChange={set("name")} />}
        </Field>
        <Field label="Công thức hiển thị" hint="Chỉ để đọc, không ảnh hưởng cách tính">
          {(id, d) => <input id={id} className="field font-mono" value={form.formula} aria-describedby={d} onChange={set("formula")} />}
        </Field>
      </div>
      <Field label="Mô tả">
        {(id) => <textarea id={id} rows={2} className="field py-2" value={form.description} onChange={set("description")} />}
      </Field>
      <ParamRows form={form} kind={kind} code={code} priors={priors} errors={shown} setParam={setParam} />
      {!isCreate && (
        <div className="flex flex-wrap items-start gap-6">
          <label className="flex items-center gap-2 pt-7 text-body"><input type="checkbox" className="accent-brand" checked={form.is_enabled} onChange={set("is_enabled")} />Bật cho người dùng chọn</label>
          <label className="flex items-center gap-2 pt-7 text-body"><input type="checkbox" className="accent-brand" checked={form.is_default} onChange={set("is_default")} />Mặc định của nhóm</label>
          <Field label="Thứ tự" error={shown.sort_order} className="w-28">
            {(id, d) => <input id={id} type="number" min="0" className="field font-mono" value={form.sort_order} aria-describedby={d} onChange={set("sort_order")} />}
          </Field>
        </div>
      )}
      {isCreate && <p className="m-0 text-caption text-ink-secondary">Sau khi thêm, bật hàm ở bảng để người dùng chọn được ở Bước 3.</p>}
    </FormDialog>
  );
}
