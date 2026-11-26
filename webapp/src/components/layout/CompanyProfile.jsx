import { useEffect, useMemo, useState } from "react";
import { hierarchyApi, projectsApi } from "../../api/projects.js";
import { useApi } from "../../hooks/useApi.js";
import { emit } from "../../lib/bus.js";
import { formatDateTime } from "../../lib/format.js";
import { ErrorState, LoadingBlock } from "../ui/AsyncState.jsx";
import { icons } from "./Icons.jsx";

const NEW_SUB = "__new__";
const EMPTY = { name: "", industry_id: "", new_industry_name: "", subindustry_id: "", new_subindustry_name: "", currency: "" };

function Field({ id, label, hint, children }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="field-label">
        {label} <span className="text-critical-text">*</span>
      </label>
      {children}
      {hint && <span className="text-tiny text-ink-muted">{hint}</span>}
    </div>
  );
}

const savedAtText = (iso) => (iso ? formatDateTime(iso) : "");

export default function CompanyProfile({ projectId, onSaved }) {
  const catalog = useApi((opts) => hierarchyApi.catalog(opts), []);
  const profile = useApi((opts) => projectsApi.getCompanyProfile({ ...opts, params: { id: projectId } }), [projectId]);
  const [form, setForm] = useState(EMPTY);
  const [saved, setSaved] = useState(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);

  useEffect(() => {
    if (profile.status === "ready") {
      setForm({ ...EMPTY, ...profile.data });
      setSaved(profile.data.saved_at ? profile.data : null);
      if (profile.data.saved_at) onSaved?.(profile.data);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile.status, profile.data]);

  const industry = useMemo(
    () => catalog.data?.industries.find((i) => i.id === form.industry_id),
    [catalog.data, form.industry_id],
  );
  const sub = industry?.subindustries.find((s) => s.id === form.subindustry_id);
  const isNewIndustry = form.industry_id === NEW_SUB;
  const isNewSub = form.subindustry_id === NEW_SUB;
  const dirty =
    !saved || Object.keys(EMPTY).some((k) => (form[k] || "") !== (saved[k] || ""));

  function update(key, value) {
    setForm((f) => ({
      ...f,
      [key]: value,
      ...(key === "industry_id" ? { subindustry_id: value === NEW_SUB ? NEW_SUB : "", new_subindustry_name: "", new_industry_name: value === NEW_SUB ? f.new_industry_name : "" } : {}),
    }));
    setSaveError(null);
  }

  async function save(e) {
    e.preventDefault();
    setSaving(true);
    setSaveError(null);
    try {
      const result = await projectsApi.putCompanyProfile({ params: { id: projectId }, body: form });
      setSaved(result);
      setForm({ ...EMPTY, ...result });
      if (isNewIndustry || isNewSub) catalog.reload();
      emit("project");
      onSaved?.(result);
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  }

  const hasBaseModel = !!catalog.data?.model_version && !/chưa có/i.test(catalog.data.model_version);
  const loading = catalog.status === "loading" || profile.status === "loading";
  const loadError = catalog.status === "error" ? catalog : profile.status === "error" ? profile : null;

  return (
    <aside
      id="company-profile"
      aria-label="Hồ sơ doanh nghiệp"
      className="box-border flex min-h-full w-full flex-col gap-4 border-r border-line bg-surface-card px-5 py-6 text-ink"
    >
      <div className="flex flex-col gap-1">
        <h2 className="m-0 text-section-title">Hồ sơ doanh nghiệp</h2>
        <span className="text-caption text-ink-secondary">
          Ngành của doanh nghiệp quyết định prior ROI học được từ các doanh nghiệp cùng ngành. Không lấy từ tệp dữ liệu.
        </span>
      </div>

      {loading ? (
        <LoadingBlock label="Đang tải hồ sơ doanh nghiệp" lines={4} />
      ) : loadError ? (
        <ErrorState error={loadError.error} onRetry={loadError.reload} />
      ) : (
        <form className="flex flex-col gap-4" onSubmit={save} noValidate>
          <Field id="pf-name" label="Tên doanh nghiệp">
            <input id="pf-name" className="field" value={form.name} onChange={(e) => update("name", e.target.value)} />
          </Field>
          <Field id="pf-ind" label="Ngành">
            <select id="pf-ind" className="field" value={form.industry_id} onChange={(e) => update("industry_id", e.target.value)}>
              <option value="">— Chọn ngành —</option>
              {catalog.data.industries.map((i) => (
                <option key={i.id} value={i.id}>{i.name}</option>
              ))}
              <option value={NEW_SUB}>Khác (thêm ngành mới)</option>
            </select>
          </Field>
          {isNewIndustry && (
            <Field id="pf-newind" label="Tên ngành mới" hint="Ngành chỉ có tên. Được lưu vào danh mục dùng chung (không phân biệt hoa thường; trùng tên sẽ dùng lại ngành đã có)">
              <input id="pf-newind" className="field" maxLength={100} placeholder="Tên ngành của bạn" value={form.new_industry_name} onChange={(e) => update("new_industry_name", e.target.value)} />
            </Field>
          )}
          <Field id="pf-sub" label="Ngành phụ" hint="Danh sách lấy từ các ngành phụ mô hình đã học">
            <select
              id="pf-sub"
              className="field"
              value={form.subindustry_id}
              disabled={!industry && !isNewIndustry}
              onChange={(e) => update("subindustry_id", e.target.value)}
            >
              <option value="">— Chọn ngành phụ —</option>
              {industry?.subindustries.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
              {(industry || isNewIndustry) && <option value={NEW_SUB}>Khác (chưa có trong mô hình)</option>}
            </select>
          </Field>
          {isNewSub && (
            <Field id="pf-newsub" label="Tên ngành phụ mới" hint="Được lưu vào danh mục để dùng cho dự án sau">
              <input
                id="pf-newsub"
                className="field"
                maxLength={100}
                placeholder="Tên ngành phụ của bạn"
                value={form.new_subindustry_name}
                onChange={(e) => update("new_subindustry_name", e.target.value)}
              />
            </Field>
          )}
          <Field
            id="pf-cur"
            label="Tiền tệ của dữ liệu"
            hint="Doanh thu và chi tiêu dùng chung tiền tệ này. Nếu tệp có cột tiền tệ, hệ thống kiểm tra khớp."
          >
            <select id="pf-cur" className="field" value={form.currency} onChange={(e) => update("currency", e.target.value)}>
              <option value="">— Chọn tiền tệ —</option>
              {catalog.data.currencies.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </Field>

          {sub && hasBaseModel && (
            <div className="flex flex-col gap-1.5 rounded-md bg-brand-tint p-3">
              <span className="flex items-center gap-1.5 text-label font-semibold text-brand">
                {icons.check}
                Có prior học được cho ngành này
              </span>
              <span className="text-caption text-ink">
                Prior của doanh nghiệp sẽ kéo theo <strong className="font-semibold">{sub.name}</strong> ({industry.name}), học từ{" "}
                {sub.n_companies} doanh nghiệp, phiên bản mô hình: {catalog.data.model_version}.
              </span>
            </div>
          )}
          {sub && !hasBaseModel && (
            <div className="flex flex-col gap-1.5 rounded-md border border-dashed border-ink-secondary bg-surface-page p-3">
              <span className="text-label font-semibold text-ink-secondary">Chưa có mô hình nền cho ngành này</span>
              <span className="text-caption text-ink-secondary">Hệ thống dùng prior chung cho mọi kênh. Khi có mô hình nền, prior sẽ được học từ các doanh nghiệp cùng ngành.</span>
            </div>
          )}
          {isNewSub && (
            <div className="flex flex-col gap-1.5 rounded-md border border-dashed border-ink-secondary bg-surface-page p-3">
              <span className="text-label font-semibold text-ink-secondary">? Ngành phụ mới, chưa có prior học sẵn</span>
              <span className="text-caption text-ink">
                Mô hình dùng prior của ngành ({industry.name}), chưa mượn được thông tin ngành phụ. Khoảng HDI có thể rộng hơn.
              </span>
            </div>
          )}

          {saveError && <ErrorState error={saveError} title="Chưa lưu được hồ sơ" />}

          <div className="flex flex-col gap-2 pt-1">
            {dirty ? (
              <button type="submit" className="btn btn-primary w-full" disabled={saving}>
                {saving ? "Đang lưu…" : "Lưu hồ sơ"}
              </button>
            ) : (
              <button type="button" className="btn w-full border border-line bg-surface-card text-good-text" disabled>
                Đã lưu
              </button>
            )}
            <span className={`text-tiny ${dirty ? "text-warning-text" : "text-ink-muted"}`}>
              {dirty ? "Có thay đổi chưa lưu" : `Lưu lần cuối: ${savedAtText(saved?.saved_at)}`}
            </span>
          </div>
        </form>
      )}
    </aside>
  );
}
