import { useState } from "react";
import { adminApi } from "../../../api/admin.js";
import { Field, FormDialog, decimalText, parseDecimal } from "../ui.jsx";

export const SAMPLER_LIMITS = {
  chains: [1, 8], warmup: [50, 10000], draws: [50, 10000], target_accept: [0.5, 0.999], cores: [1, 64],
};
const CODE_PATTERN = /^[a-z0-9_.-]+$/;
const isInt = (s) => /^\d+$/.test(String(s).trim());

function initialForm(p) {
  return {
    code: p?.code ?? "", name: p?.name ?? "",
    chains: String(p?.chains ?? 4), warmup: String(p?.warmup ?? 1000), draws: String(p?.draws ?? 1000),
    target_accept: decimalText(p?.target_accept ?? 0.95),
    coresAuto: p ? p.cores === "auto" : true, cores: p && p.cores !== "auto" ? String(p.cores) : "4",
    compile_mode: p?.compile_mode ?? "", is_default: p?.is_default ?? false,
  };
}

function intError(text, [lo, hi]) {
  if (!isInt(text)) return "Nhập số nguyên.";
  const v = Number(text);
  return v < lo || v > hi ? `Từ ${lo} đến ${hi}.` : "";
}

function validate(f, isCreate) {
  const e = {};
  if (isCreate && !CODE_PATTERN.test(f.code.trim())) e.code = f.code.trim() ? "Chỉ dùng chữ thường không dấu, số và các dấu . _ -" : "Nhập mã.";
  if (!f.name.trim()) e.name = "Nhập tên.";
  for (const key of ["chains", "warmup", "draws"]) {
    const msg = intError(f[key], SAMPLER_LIMITS[key]);
    if (msg) e[key] = msg;
  }
  const ta = parseDecimal(f.target_accept);
  if (Number.isNaN(ta) || ta < 0.5 || ta > 0.999) e.target_accept = "Từ 0,5 đến 0,999.";
  if (!f.coresAuto) {
    const msg = intError(f.cores, SAMPLER_LIMITS.cores);
    if (msg) e.cores = msg;
  }
  return e;
}

function NumberField({ label, value, error, hint, onChange }) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(id, d) => <input id={id} inputMode="decimal" className="field font-mono" value={value} aria-invalid={!!error || undefined} aria-describedby={d} onChange={(e) => onChange(e.target.value)} />}
    </Field>
  );
}

export default function SamplerForm({ profile, onClose, onSaved }) {
  const isCreate = !profile;
  const [form, setForm] = useState(() => initialForm(profile));
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState({ code: "", general: "" });
  const errors = validate(form, isCreate);
  const set = (key) => (v) => setForm((f) => ({ ...f, [key]: v }));

  async function submit() {
    setTouched(true);
    if (Object.keys(errors).length) return;
    setBusy(true);
    setServerError({ code: "", general: "" });
    const body = {
      name: form.name.trim(), chains: Number(form.chains), warmup: Number(form.warmup), draws: Number(form.draws),
      target_accept: parseDecimal(form.target_accept), cores: form.coresAuto ? "auto" : Number(form.cores),
      compile_mode: form.compile_mode || null, is_default: form.is_default,
    };
    try {
      if (isCreate) await adminApi.samplers.create({ body: { code: form.code.trim(), ...body } });
      else await adminApi.samplers.update({ params: { id: profile.id }, body });
      onSaved(isCreate ? "Đã thêm bộ cấu hình." : "Đã lưu bộ cấu hình.");
    } catch (err) {
      setServerError(err.status === 409 && isCreate ? { code: err.message, general: "" } : { code: "", general: err.message });
      setBusy(false);
    }
  }

  return (
    <FormDialog open title={isCreate ? "Thêm bộ cấu hình lấy mẫu" : `Sửa bộ ${profile.code}`} busy={busy} error={serverError.general} onSubmit={submit} onClose={onClose}
      description="Áp dụng cho các lần fit mới. Biến môi trường MMM_SAMPLER=fast vẫn chọn bộ có mã fast.">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label="Mã" error={(isCreate && touched && errors.code) || serverError.code} hint={isCreate ? "Không đổi được sau khi tạo" : undefined}>
          {(id, d) => <input id={id} className="field" value={form.code} disabled={!isCreate} aria-describedby={d} onChange={(e) => set("code")(e.target.value)} />}
        </Field>
        <Field label="Tên" error={touched && errors.name}>
          {(id, d) => <input id={id} className="field" value={form.name} aria-describedby={d} onChange={(e) => set("name")(e.target.value)} />}
        </Field>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <NumberField label="Số chain" value={form.chains} error={errors.chains} hint="1 đến 8" onChange={set("chains")} />
        <NumberField label="Warmup" value={form.warmup} error={errors.warmup} hint="50 đến 10000" onChange={set("warmup")} />
        <NumberField label="Draws" value={form.draws} error={errors.draws} hint="50 đến 10000" onChange={set("draws")} />
        <NumberField label="target_accept" value={form.target_accept} error={errors.target_accept} hint="0,5 đến 0,999" onChange={set("target_accept")} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
          <legend className="pb-1 text-label">Số lõi CPU (cores)</legend>
          <label className="flex items-center gap-2 text-body"><input type="radio" className="accent-brand" checked={form.coresAuto} onChange={() => set("coresAuto")(true)} />Tự động (bằng số chain, không quá số lõi máy)</label>
          <label className="flex items-center gap-2 text-body"><input type="radio" className="accent-brand" checked={!form.coresAuto} onChange={() => set("coresAuto")(false)} />Cố định</label>
          {!form.coresAuto && <NumberField label="Số lõi" value={form.cores} error={errors.cores} hint="1 đến 64" onChange={set("cores")} />}
        </fieldset>
        <Field label="Chế độ biên dịch (compile_mode)" hint="NUMBA cho máy không có trình biên dịch C++">
          {(id, d) => (
            <select id={id} className="field" value={form.compile_mode} aria-describedby={d} onChange={(e) => set("compile_mode")(e.target.value)}>
              <option value="">Mặc định của PyTensor</option>
              <option value="NUMBA">NUMBA</option>
            </select>
          )}
        </Field>
      </div>
      <label className="flex items-center gap-2 text-body">
        <input type="checkbox" className="accent-brand" checked={form.is_default} disabled={profile?.is_default} onChange={(e) => set("is_default")(e.target.checked)} />
        Dùng làm bộ mặc định
      </label>
    </FormDialog>
  );
}
