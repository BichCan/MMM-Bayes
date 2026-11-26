import { icons } from "../../components/layout/Icons.jsx";
import { useState } from "react";
import ConfirmDialog from "../../components/ui/ConfirmDialog.jsx";
import { Link } from "react-router-dom";
import { AsyncView, EmptyState, TableSkeleton } from "../../components/ui/AsyncState.jsx";
import { modelApi, isTerminal } from "../../api/model.js";
import { stepPath } from "../../components/layout/routes.js";
import { useApi } from "../../hooks/useApi.js";
import { formatDateTime, formatDuration, formatTime } from "../../lib/format.js";

const STAGE_ICON = { done: icons.check, running: icons.spinner, failed: icons.error, pending: null };
const STAGE_CLS = { done: "text-good-text", running: "text-brand", failed: "text-critical-text", pending: "text-ink-muted" };

function ProgressBar({ value, label, tone = "brand" }) {
  const color = tone === "muted" ? "bg-line-strong" : "bg-brand";
  return (
    <span role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} aria-label={label} className="block h-2.5 w-full overflow-hidden rounded-sm bg-surface-sunken">
      <span className={`block h-full w-full origin-left rounded-sm ${color}`} style={{ transform: `scaleX(${Math.max(0, Math.min(value, 100)) / 100})`, transition: "transform .6s linear" }} />
    </span>
  );
}

function Stages({ stages }) {
  return (
    <ol aria-label="Các giai đoạn" className="m-0 grid list-none grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-3 p-0">
      {stages.map((s) => (
        <li key={s.name} className="flex flex-col gap-1.5">
          <ProgressBar value={Math.round(s.pct)} label={s.name} tone={s.status === "pending" ? "muted" : "brand"} />
          <span className={`inline-flex items-center gap-1.5 text-label ${STAGE_CLS[s.status]}`}>
            {STAGE_ICON[s.status]} {s.name}
            {s.status === "running" ? `, ${Math.round(s.pct)}%` : ""}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Notify({ enabled, onChange }) {
  return (
    <label className="flex items-center gap-2.5 text-data">
      <input type="checkbox" className="m-0 h-4 w-4 accent-brand" checked={enabled} onChange={(e) => onChange(e.target.checked)} />
      Thông báo trên trình duyệt khi xong hoặc lỗi
    </label>
  );
}

function RunningCard({ job, projectId, onCancel, notify, onNotify }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirmStop, setConfirmStop] = useState(false);
  const stopping = job.status === "stopping";
  const current = job.stages.find((s) => s.status === "running");
  const startedAt = new Date(job.started_at);

  async function cancel() {
    setConfirmStop(false);
    setBusy(true);
    setError("");
    try {
      await onCancel();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <section className="card flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <span className={`text-label ${stopping ? "text-warning-text" : "text-brand"}`}>
            {job.status === "queued" ? "Đang xếp hàng" : stopping ? "Đang dừng…" : "Đang chạy"}, lần fit #{job.number}
          </span>
          <h2 className="m-0 text-section-title">{stopping ? "Đang dừng lần fit" : current ? `${current.name === "Lấy mẫu" ? "Đang lấy mẫu posterior" : current.name}` : "Đang chuẩn bị"}</h2>
          <span className="text-caption text-ink-secondary">Chạy trong worker nền: bạn có thể đóng tab; mở lại dự án sẽ thấy tiến độ.</span>
        </div>
        <button type="button" className="btn btn-danger" disabled={busy || stopping} onClick={() => setConfirmStop(true)}>{stopping ? "Đang dừng…" : "Dừng fit"}</button>
      </div>
      {error && <p role="alert" className="m-0 text-data text-critical-text">{error}</p>}
      <div className="flex flex-col gap-1.5">
        <div className="flex justify-between text-label"><span>Tổng tiến độ</span><span className="font-mono">{job.progress}%</span></div>
        <ProgressBar value={job.progress} label="Tổng tiến độ fit" />
      </div>
      <Stages stages={job.stages} />
      <dl className="m-0 grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-4">
        <div><dt className="text-caption text-ink-secondary">Bắt đầu</dt><dd className="m-0 font-mono text-body">{formatTime(job.started_at)}</dd></div>
        <div><dt className="text-caption text-ink-secondary">Đã chạy</dt><dd className="m-0 font-mono text-body">{formatDuration(job.elapsed_s)}</dd></div>
        <div><dt className="text-caption text-ink-secondary">Còn lại ước tính</dt><dd className="m-0 font-mono text-body">{job.eta_s != null ? `~${formatDuration(job.eta_s)}` : "—"}</dd></div>
        <div><dt className="text-caption text-ink-secondary">Divergence tạm thời</dt><dd className={`m-0 font-mono text-body ${job.divergences_so_far ? "text-warning-text" : ""}`}>{job.divergences_so_far}</dd></div>
      </dl>
      <Notify enabled={notify} onChange={onNotify} />
      <ConfirmDialog open={confirmStop} title="Dừng lần fit này?" confirmLabel="Dừng fit" cancelLabel="Tiếp tục chạy" onConfirm={cancel} onCancel={() => setConfirmStop(false)}>
        Tiến độ đã chạy ({job.progress}%, {formatDuration(job.elapsed_s)}) sẽ mất và không khôi phục được. Muốn có kết quả phải fit lại từ đầu.
      </ConfirmDialog>
    </section>
  );
}

function StoppedCard({ job, projectId }) {
  return (
    <section className="card flex flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <span className="text-label text-ink-secondary">■ Đã dừng</span>
          <h2 className="m-0 text-section-title">Lần fit #{job.number} đã dừng ở {job.progress}%</h2>
          <span className="max-w-[640px] text-data text-ink-secondary">Mẫu đã lấy chưa đủ nên không tạo kết quả; bước Chẩn đoán và Báo cáo giữ kết quả của lần fit đạt gần nhất (nếu có).</span>
        </div>
        <div className="flex gap-2">
          <Link to={`?tab=confirm`} className="btn btn-secondary">Chỉnh cấu hình và fit lại</Link>
        </div>
      </div>
      <ProgressBar value={job.progress} label="Tiến độ khi dừng" tone="muted" />
      <span className="text-caption text-ink-muted">Dừng sau {formatDuration(job.elapsed_s)}</span>
    </section>
  );
}

function ErrorCard({ job, projectId }) {
  const q = useApi((o) => modelApi.jobError({ ...o, params: { id: job.job_id } }), [job.job_id], { isEmpty: () => false });
  const [copied, setCopied] = useState(false);
  const CATEGORY = { data: "Dữ liệu", features: "Đặc trưng / prior", sampler: "Sampler / tài nguyên", model: "Lỗi nội bộ của mô hình", unknown: "Không nhận diện được" };
  const STEP = { data: "bước 1 hoặc 2", features: "bước 3", sampler: "cài đặt sampler ở bước 4", model: "", unknown: "" };
  return (
    <AsyncView query={q} errorTitle="Không tải được chi tiết lỗi">
      {(e) => (
        <section className="card flex flex-col gap-4">
          <div className="flex flex-col gap-0.5">
            <span className="text-label text-critical-text">Lỗi, lần fit #{job.number}</span>
            <span className="text-caption text-ink-muted">Dừng ở giai đoạn “{e.failed_stage}”</span>
          </div>
          <div className="flex flex-wrap items-start justify-between gap-4 rounded-md border border-critical-text bg-critical-bg p-4">
            <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-1">
              <span className="text-caption text-ink-secondary">Nguyên nhân hệ thống nhận diện</span>
              <span className="text-body font-semibold">{e.title}</span>
              <span className="text-data">{e.message}</span>
              <span className="text-caption text-ink-secondary">Nhóm lỗi: <strong className="font-semibold">{CATEGORY[e.category] ?? CATEGORY.unknown}</strong>{STEP[e.category] && `, liên quan ${STEP[e.category]}`}</span>
            </div>
            <div className="flex flex-col gap-2">
              {e.category === "data" && (
                <>
                  <Link to={`/projects/${projectId}/${stepPath("quality")}`} className="btn btn-secondary">Sửa ở bước 2, Giá trị thiếu</Link>
                  <Link to={`/projects/${projectId}/${stepPath("upload")}`} className="btn btn-secondary">Hoặc bỏ kênh {e.target}, bước 1</Link>
                </>
              )}
              {e.category === "features" && <Link to={`/projects/${projectId}/${stepPath("features")}`} className="btn btn-secondary">Sửa ở bước 3</Link>}
              {e.category === "sampler" && <Link to="?tab=confirm" className="btn btn-secondary">Xem thông số sampler (đọc)</Link>}
              {(e.category === "model" || !CATEGORY[e.category]) && <span className="max-w-[260px] text-caption text-ink-secondary">Không phải lỗi do dữ liệu hay cấu hình của bạn. Thử fit lại; nếu vẫn lỗi, gửi phần nguyên văn bên dưới cho người quản trị.</span>}
            </div>
          </div>
          <details>
            <summary className="cursor-pointer text-label">Xem nguyên văn thông báo lỗi</summary>
            <pre className="my-2 overflow-x-auto whitespace-pre-wrap rounded-md bg-ink p-3 font-mono text-caption text-[#f0efec]">{e.raw}</pre>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(e.raw);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                } catch {
                  setCopied(false);
                }
              }}
            >
              {copied ? "Đã sao chép" : "Sao chép lỗi"}
            </button>
          </details>
          <div className="flex gap-2">
            <Link to="?tab=confirm" className="btn btn-primary">Chỉnh cấu hình và fit lại</Link>
          </div>
        </section>
      )}
    </AsyncView>
  );
}

function DoneCard({ job }) {
  return (
    <section className="card flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-col gap-1">
        <span className="text-label text-good-text">Hoàn tất, lần fit #{job.number}</span>
        <h2 className="m-0 text-section-title">Fit xong sau {formatDuration(job.elapsed_s)}</h2>
        <span className="text-data text-ink-secondary">Xem kết quả chẩn đoán để biết kết quả có đáng tin không.</span>
      </div>
      <Link to="?tab=diag" className="btn btn-primary">Xem chẩn đoán</Link>
    </section>
  );
}

const RESULT = {
  running: { text: "Đang chạy", cls: "text-brand" },
  queued: { text: "Đang xếp hàng", cls: "text-brand" },
  stopping: { text: "■ Đang dừng", cls: "text-warning-text" },
  stopped: { text: "■ Đã dừng", cls: "text-ink-secondary" },
  failed: { text: "Lỗi", cls: "text-critical-text" },
  succeeded: { text: "Hoàn tất", cls: "text-good-text" },
};

function History({ query, onShowError }) {
  return (
    <section className="card flex flex-col gap-3 px-0">
      <h2 className="m-0 px-6 text-section-title">Các lần fit của dự án</h2>
      <AsyncView loading={<TableSkeleton rows={4} />} query={query} empty={<EmptyState title="Chưa có lần fit nào" description="Xác nhận cấu hình rồi bắt đầu fit ở tab Xác nhận cấu hình." />} errorTitle="Không tải được lịch sử fit">
        {(rows) => (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] border-collapse">
              <thead>
                <tr><th className="th pl-6">Lần</th><th className="th">Bắt đầu</th><th className="th">Thời lượng</th><th className="th">Kết quả</th><th className="th pr-6" /></tr>
              </thead>
              <tbody>
                {rows.map((f) => {
                  const r = RESULT[f.status];
                  return (
                    <tr key={f.fit_id}>
                      <td className="td pl-6 font-mono">#{f.number}</td>
                      <td className="td font-mono">{formatDateTime(f.started_at)}</td>
                      <td className="td font-mono">{formatDuration(f.elapsed_s)}{isTerminal(f.status) ? "" : "…"}</td>
                      <td className={`td text-label ${r.cls}`}>
                        {r.text}
                        {f.status === "succeeded" && f.passed === false && <span className="ml-1 text-warning-text">chẩn đoán chưa đạt</span>}
                      </td>
                      <td className="td pr-6">{f.has_error && <button type="button" className="border-0 bg-transparent p-0 text-label text-brand underline" onClick={() => onShowError(f)}>Xem lỗi</button>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </AsyncView>
    </section>
  );
}

export default function FitTab({ projectId, job, fits, onCancel, notify, onNotify }) {
  const [shown, setShown] = useState(null);
  const view = shown ?? job;
  return (
    <>
      {!view ? (
        <section className="card"><EmptyState title="Chưa có lần fit nào" description="Xác nhận cấu hình rồi bắt đầu fit ở tab Xác nhận cấu hình." action={<Link to="?tab=confirm" className="btn btn-primary">Về Xác nhận cấu hình</Link>} /></section>
      ) : ["queued", "running", "stopping"].includes(view.status) ? (
        <RunningCard job={view} projectId={projectId} onCancel={onCancel} notify={notify} onNotify={onNotify} />
      ) : view.status === "stopped" ? (
        <StoppedCard job={view} projectId={projectId} />
      ) : view.status === "failed" ? (
        <ErrorCard job={view} projectId={projectId} />
      ) : (
        <DoneCard job={view} />
      )}
      <History query={fits} onShowError={(f) => setShown({ job_id: f.job_id, number: f.number, status: "failed", progress: f.progress, stages: [] })} />
    </>
  );
}
