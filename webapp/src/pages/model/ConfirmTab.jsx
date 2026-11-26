import { icons } from "../../components/layout/Icons.jsx";
import HelpTip from "../../components/ui/HelpTip.jsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { AsyncView, WarningNote } from "../../components/ui/AsyncState.jsx";
import { useApi } from "../../hooks/useApi.js";
import { emit } from "../../lib/bus.js";
import { modelApi } from "../../api/model.js";
import { stepPath } from "../../components/layout/routes.js";

const SOURCE_LABELS = [["learned", "Học được"], ["default", "Mặc định"], ["manual", "Tự nhập"]];

function sourceCounts(bySource) {
  if (!bySource) return "";
  return SOURCE_LABELS.filter(([key]) => bySource[key] > 0).map(([key, label]) => `${label}: ${bySource[key]} kênh`).join(", ");
}

function Row({ c, projectId }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-t border-line py-3 first:border-t-0">
      <div className="flex min-w-0 flex-[1_1_320px] flex-col gap-0.5">
        <span className="flex items-center gap-2 text-body">
          <span aria-hidden="true" className={`inline-flex w-4 justify-center ${c.enabled ? "text-good-text" : "text-ink-muted"}`}>{c.enabled ? icons.check : icons.draft}</span>
          <span className={c.enabled ? "" : "text-ink-muted"}>{c.label}</span>
          {c.help && <HelpTip text={c.help} label={c.label} />}
        </span>
        <span className="pl-6 text-caption text-ink-secondary">{c.note}</span>
        {!c.enabled && c.reason && <span className="pl-6 text-caption text-warning-text">Thành phần tắt: {c.reason}</span>}
        {c.channels && (
          <ul className="m-0 mt-1 flex list-none flex-col gap-1 p-0 pl-6">
            {c.channels.map((ch) => (
              <li key={ch.id} className="flex flex-wrap gap-x-3 text-caption text-ink-secondary">
                <span className="font-medium text-ink">{ch.name}</span>
                <span>{ch.adstock}, lag {ch.max_lag}</span>
                <span>{ch.saturation}</span>
                <span className="min-w-0 break-words">Prior ROI: {ch.prior}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {c.fix && <Link to={`/projects/${projectId}/${stepPath(c.fix.step)}${c.fix.step === "features" ? (c.id === "calendar" ? "#events" : c.id === "spikes" ? "#spikes" : "#transforms") : ""}`} className="text-caption">{c.fix.label}</Link>}
    </div>
  );
}

export default function ConfirmTab({ projectId, running, onStarted, mockMode }) {
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const query = useApi((o) => modelApi.config({ ...o, params: { id: projectId } }), [projectId, version], { isEmpty: () => false });

  async function confirm() {
    setBusy("confirm");
    setError("");
    try {
      await modelApi.confirm({ params: { id: projectId }, body: { config_hash: query.data.config_hash } });
      setVersion((v) => v + 1);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  async function start() {
    setBusy("start");
    setError("");
    try {
      const r = await modelApi.startFit({ params: { id: projectId }, body: { config_hash: query.data.config_hash, mock: mockMode } });
      emit("worker");
      emit("project");
      onStarted(r);
    } catch (err) {
      setError(err.message);
      setBusy("");
    }
  }

  if (query.status === "error" && query.error?.status === 409) {
    return (
      <WarningNote
        title="Cần chọn lại hàm biến đổi ở bước 3"
        actions={<Link to={`/projects/${projectId}/${stepPath("features")}#transforms`} className="btn btn-primary">Về bước 3: Adstock, bão hòa và prior</Link>}
      >
        {query.error.message}
      </WarningNote>
    );
  }

  return (
    <AsyncView query={query} errorTitle="Không tải được cấu hình mô hình">
      {(c) => (
        <>
          <div className="flex flex-wrap items-start gap-4">
            <section className="card flex min-w-0 flex-[3_1_480px] flex-col">
              <h2 className="m-0 text-section-title">Thành phần sẽ dùng</h2>
              <span className="mb-1 text-caption text-ink-secondary">Đọc lại trước khi fit. Muốn sửa, quay về bước tương ứng.</span>
              {c.components.map((comp) => <Row key={comp.id} c={comp} projectId={projectId} />)}
            </section>
            <div className="flex min-w-0 flex-[2_1_300px] flex-col gap-4">
              <section className="card flex flex-col gap-3">
                <h2 className="m-0 text-section-title">Nguồn prior ROI</h2>
                <div className="flex flex-wrap items-center gap-2 text-body">
                  <span className="rounded-sm bg-surface-sunken px-2 py-1">{c.prior_source.industry ?? "—"}</span>
                  <span aria-hidden="true" className="text-ink-muted">→</span>
                  <span className="rounded-sm bg-surface-sunken px-2 py-1">{c.prior_source.subindustry ?? "—"}</span>
                  <span aria-hidden="true" className="text-ink-muted">→</span>
                  <span className="rounded-sm bg-brand-tint px-2 py-1 font-medium text-brand">{c.prior_source.company ?? "—"}</span>
                </div>
                <span className="text-caption text-ink-secondary">
                  Mô hình nền: {c.prior_source.model_version}
                  {c.prior_source.n_companies ? `, prior học từ ${c.prior_source.n_companies} doanh nghiệp` : ""}
                </span>
                {sourceCounts(c.prior_source.channels_by_source) && (
                  <span className="text-caption text-ink-secondary">{sourceCounts(c.prior_source.channels_by_source)}</span>
                )}
                <Link to={`/projects/${projectId}/upload`} className="text-label">Sửa hồ sơ doanh nghiệp, bước 1</Link>
              </section>
              <section className="card flex flex-col gap-2">
                <h2 className="m-0 text-section-title">Thời gian ước tính</h2>
                <span className="font-mono text-metric">~{c.estimate_minutes} phút</span>
                <span className="text-caption text-ink-secondary">Ước tính từ lần chạy trước trên máy này. Fit chạy trong worker nền, có thể đóng tab.</span>
              </section>
              <details className="card">
                <summary className="cursor-pointer text-section-title">Cài đặt sampler (nâng cao)</summary>
                <dl className="m-0 mt-3 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 text-data">
                  <dt className="text-ink-secondary">Số chuỗi</dt><dd className="m-0 font-mono">{c.sampler.chains}</dd>
                  <dt className="text-ink-secondary">Warmup / mẫu</dt><dd className="m-0 font-mono">{c.sampler.warmup} / {c.sampler.draws}</dd>
                  <dt className="text-ink-secondary">target_accept</dt><dd className="m-0 font-mono">{String(c.sampler.target_accept).replace(".", ",")}</dd>
                </dl>
              </details>
            </div>
          </div>

          <footer className="card flex flex-wrap items-center justify-between gap-3">
            <span className={`text-label ${c.confirmed ? "text-good-text" : "text-ink-secondary"}`}>
              {running ? "Dự án đang có một lần fit chạy; xem ở tab Theo dõi fit." : c.confirmed ? "Đã xác nhận cấu hình. Bạn có thể bắt đầu fit." : "Hãy đọc lại các thành phần và cảnh báo dữ liệu, rồi xác nhận cấu hình."}
            </span>
            <div className="flex flex-wrap items-center gap-3">
              {error && <span role="alert" className="text-caption text-critical-text">{error}</span>}
              {!c.confirmed && (
                <button type="button" className="btn btn-secondary" disabled={!!busy} onClick={confirm}>
                  {busy === "confirm" ? "Đang xác nhận…" : "Xác nhận cấu hình"}
                </button>
              )}
              <button type="button" className="btn btn-primary" disabled={!c.confirmed || !!busy || running} onClick={start}>
                {busy === "start" ? "Đang khởi động…" : "Bắt đầu fit"}
              </button>
            </div>
          </footer>
        </>
      )}
    </AsyncView>
  );
}

