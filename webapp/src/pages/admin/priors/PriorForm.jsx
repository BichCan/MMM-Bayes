import { useEffect, useMemo, useState } from "react";
import { PRIOR_SCOPES, PRIOR_SOURCES, PRIOR_STATUSES, adminApi } from "../../../api/admin.js";
import { Skeleton } from "../../../components/ui/AsyncState.jsx";
import { Field, FormDialog, decimalText, parseDecimal, useDebounced } from "../ui.jsx";
import DensityChart from "./DensityChart.jsx";

const NEEDS_INDUSTRY = ["industry", "industry_channel"];
const NEEDS_CHANNEL = ["channel", "industry_channel"];
const CODE_PATTERN = /^[a-z0-9_.-]+$/;
const TARGET_HINTS = ["roi", "intercept", "trend", "sigma", "adstock.geometric.alpha", "adstock.weibull.shape", "adstock.weibull.scale", "saturation.hill.ec", "saturation.hill.slope", "saturation.logistic.lam"];

function initialForm(prior, distributions, categories) {
  const dist = distributions.find((d) => d.code === prior?.distribution) ?? distributions[0];
  const params = Object.fromEntries((dist?.params ?? []).map((p) => [p.name, decimalText(prior?.params?.[p.name] ?? p.default)]));
  return {
    code: prior?.code ?? "",
    name: prior?.name ?? "",
    category_id: String(prior?.category?.id ?? categories[0]?.id ?? ""),
    target: prior?.target ?? "",
    distribution: dist?.code ?? "",
    params,
    scope: prior?.scope ?? "global",
    industry: prior?.industry ?? "",
    channel: prior?.channel ?? "",
    source: prior?.source ?? "manual",
    status: prior?.status ?? "draft",
    description: prior?.description ?? "",
  };
}

function paramError(spec, text) {
  const v = parseDecimal(text);
  if (Number.isNaN(v)) return "Nhập một số.";
  if (spec.min != null && v < spec.min) return `Phải từ ${decimalText(spec.min)} trở lên.`;
  if (spec.max != null && v > spec.max) return `Không được lớn hơn ${decimalText(spec.max)}.`;
  return "";
}

function validate(form, dist, isCreate) {
  const errors = {};
  if (isCreate && !form.code.trim()) errors.code = "Nhập mã prior.";
  else if (isCreate && !CODE_PATTERN.test(form.code.trim())) errors.code = "Chỉ dùng chữ thường không dấu, số và các dấu . _ -";
  if (!form.name.trim()) errors.name = "Nhập tên prior.";
  if (!form.category_id) errors.category_id = "Chọn phân loại.";
  if (!form.target.trim()) errors.target = "Nhập tham số áp dụng.";
  if (NEEDS_INDUSTRY.includes(form.scope) && !form.industry.trim()) errors.industry = "Phạm vi này cần ngành.";
  if (NEEDS_CHANNEL.includes(form.scope) && !form.channel.trim()) errors.channel = "Phạm vi này cần kênh.";
  for (const p of dist?.params ?? []) {
    const e = paramError(p, form.params[p.name]);
    if (e) errors[`param:${p.name}`] = e;
  }
  return errors;
}

function usePreview(distribution, params, valid) {
  const key = useDebounced(valid ? JSON.stringify({ distribution, params }) : "", 400);
  const [state, setState] = useState({ data: null, error: "" });
  useEffect(() => {
    if (!key) return undefined;
    let cancelled = false;
    adminApi.priors.preview({ body: JSON.parse(key), background: true })
      .then((data) => { if (!cancelled) setState({ data, error: "" }); })
      .catch((err) => { if (!cancelled) setState({ data: null, error: err.message }); });
    return () => { cancelled = true; };
  }, [key]);
  return state;
}

function ParamInputs({ dist, form, errors, setParam }) {
  if (!dist) return null;
  return (
    <fieldset className="m-0 flex flex-col gap-2 rounded-md border border-line p-3">
      <legend className="px-1 text-label">Tham số của {dist.label}</legend>
      <span className="text-caption text-ink-muted">Miền giá trị: {dist.support}</span>
      <div className="flex flex-wrap gap-3">
        {dist.params.map((p) => (
          <Field key={p.name} className="flex-[1_1_140px]" label={p.label} error={errors[`param:${p.name}`]}
            hint={[p.min != null && `từ ${decimalText(p.min)}`, p.max != null && `tới ${decimalText(p.max)}`].filter(Boolean).join(" ") || "không giới hạn"}>
            {(id, describedBy) => (
              <input id={id} inputMode="decimal" className="field font-mono" value={form.params[p.name] ?? ""}
                aria-invalid={!!errors[`param:${p.name}`] || undefined} aria-describedby={describedBy} onChange={(e) => setParam(p.name, e.target.value)} />
            )}
          </Field>
        ))}
      </div>
    </fieldset>
  );
}

function TextField({ label, value, error, hint, onChange, disabled, list, multiline }) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(id, describedBy) => (multiline
        ? <textarea id={id} rows={3} className="field py-2" value={value} aria-describedby={describedBy} onChange={(e) => onChange(e.target.value)} />
        : <input id={id} className="field" value={value} list={list} disabled={disabled} aria-invalid={!!error || undefined} aria-describedby={describedBy} onChange={(e) => onChange(e.target.value)} />)}
    </Field>
  );
}

function SelectField({ label, value, options, error, onChange }) {
  return (
    <Field label={label} error={error}>
      {(id, describedBy) => (
        <select id={id} className="field" value={value} aria-describedby={describedBy} onChange={(e) => onChange(e.target.value)}>
          {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
        </select>
      )}
    </Field>
  );
}

function bodyOf(form, dist, isCreate) {
  const body = {
    name: form.name.trim(), category_id: Number(form.category_id), target: form.target.trim(), distribution: form.distribution,
    params: Object.fromEntries(dist.params.map((p) => [p.name, parseDecimal(form.params[p.name])])),
    scope: form.scope,
    industry: NEEDS_INDUSTRY.includes(form.scope) ? form.industry.trim() : null,
    channel: NEEDS_CHANNEL.includes(form.scope) ? form.channel.trim() : null,
    source: form.source, status: form.status, description: form.description.trim() || null,
  };
  return isCreate ? { code: form.code.trim(), ...body } : body;
}

export default function PriorForm({ open, prior, categories, distributions, onClose, onSaved }) {
  const isCreate = !prior;
  const [form, setForm] = useState(() => initialForm(prior, distributions, categories));
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState({ code: "", general: "" });
  const dist = distributions.find((d) => d.code === form.distribution);
  const errors = useMemo(() => validate(form, dist, isCreate), [form, dist, isCreate]);
  const paramsValid = !!dist && dist.params.every((p) => !errors[`param:${p.name}`]);
  const parsedParams = dist ? Object.fromEntries(dist.params.map((p) => [p.name, parseDecimal(form.params[p.name])])) : {};
  const preview = usePreview(form.distribution, parsedParams, paramsValid);
  const shown = touched ? errors : Object.fromEntries(Object.entries(errors).filter(([k]) => k.startsWith("param:")));

  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));
  const setParam = (name, value) => setForm((f) => ({ ...f, params: { ...f.params, [name]: value } }));
  function changeDistribution(code) {
    const next = distributions.find((d) => d.code === code);
    setForm((f) => ({ ...f, distribution: code, params: Object.fromEntries((next?.params ?? []).map((p) => [p.name, decimalText(p.default)])) }));
  }

  async function submit() {
    setTouched(true);
    if (Object.keys(errors).length) return;
    setBusy(true);
    setServerError({ code: "", general: "" });
    try {
      const body = bodyOf(form, dist, isCreate);
      if (isCreate) await adminApi.priors.create({ body });
      else await adminApi.priors.update({ params: { id: prior.id }, body });
      onSaved();
    } catch (err) {
      setServerError(err.status === 409 && isCreate ? { code: err.message, general: "" } : { code: "", general: err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <FormDialog open={open} wide title={isCreate ? "Thêm prior" : `Sửa prior ${prior.code}`} busy={busy} error={serverError.general}
      description="Thay đổi chỉ áp dụng cho các lần fit mới; lần fit cũ giữ nguyên prior đã chụp." onSubmit={submit} onClose={onClose}>
      <div className="flex flex-wrap gap-6">
        <div className="flex min-w-[300px] flex-[1_1_420px] flex-col gap-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <TextField label="Mã" value={form.code} disabled={!isCreate} error={shown.code || serverError.code} hint={isCreate ? "Duy nhất, không đổi được sau khi tạo" : undefined} onChange={set("code")} />
            <TextField label="Tên" value={form.name} error={shown.name} onChange={set("name")} />
            <SelectField label="Phân loại" value={form.category_id} error={shown.category_id} options={categories.map((c) => [String(c.id), c.name])} onChange={set("category_id")} />
            <TextField label="Tham số áp dụng (target)" value={form.target} error={shown.target} list="prior-targets" hint="Ví dụ roi, adstock.weibull.shape" onChange={set("target")} />
          </div>
          <datalist id="prior-targets">{TARGET_HINTS.map((t) => <option key={t} value={t} />)}</datalist>
          <SelectField label="Phân phối" value={form.distribution} options={distributions.map((d) => [d.code, d.label])} onChange={changeDistribution} />
          <ParamInputs dist={dist} form={form} errors={shown} setParam={setParam} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <SelectField label="Phạm vi" value={form.scope} options={Object.entries(PRIOR_SCOPES)} onChange={set("scope")} />
            <SelectField label="Nguồn" value={form.source} options={Object.entries(PRIOR_SOURCES)} onChange={set("source")} />
            <SelectField label="Trạng thái" value={form.status} options={Object.entries(PRIOR_STATUSES)} onChange={set("status")} />
          </div>
          {(NEEDS_INDUSTRY.includes(form.scope) || NEEDS_CHANNEL.includes(form.scope)) && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {NEEDS_INDUSTRY.includes(form.scope) && <TextField label="Ngành" value={form.industry} error={shown.industry} hint="Ví dụ Apparel" onChange={set("industry")} />}
              {NEEDS_CHANNEL.includes(form.scope) && <TextField label="Kênh" value={form.channel} error={shown.channel} hint="Ví dụ google_pmax" onChange={set("channel")} />}
            </div>
          )}
          <TextField label="Mô tả" value={form.description} multiline onChange={set("description")} />
        </div>
        <div className="flex min-w-[280px] flex-[1_1_320px] flex-col gap-2">
          <span className="text-label">Xem trước mật độ</span>
          {!paramsValid && <span className="text-caption text-ink-muted">Sửa tham số không hợp lệ để xem trước.</span>}
          {paramsValid && preview.error && <span role="alert" className="text-caption text-critical-text">{preview.error}</span>}
          {paramsValid && !preview.error && (preview.data ? <DensityChart preview={preview.data} /> : <Skeleton className="h-[156px]" />)}
          <span className="text-caption text-ink-muted">Vạch đứt là trung vị; dải dưới trục là khoảng HDI 94%.</span>
        </div>
      </div>
    </FormDialog>
  );
}
