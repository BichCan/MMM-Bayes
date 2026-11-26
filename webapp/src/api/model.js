import { apiMockMode, ApiError, endpoint } from "./client.js";
import { projects } from "./mocks/data.js";
import { activeFit, buildConfig, computeJob, fitStore, findFit, findJob, latestResultFit, startFit } from "./mocks/model.js";
import { logActivity } from "./activity.js";

const TERMINAL = ["succeeded", "failed", "stopped"];
export const isTerminal = (status) => TERMINAL.includes(status);

function config(projectId) {
  const c = buildConfig(projectId);
  if (!c) throw new ApiError("Dự án chưa có ánh xạ cột. Hãy hoàn tất Bước 1–3 trước khi huấn luyện.", { status: 404 });
  return c;
}

export const modelApi = {
  config: endpoint({
    implemented: true,
    path: "/api/projects/{id}/model-config",
    mock: ({ params }) => {
      const c = config(params.id);
      return { ...c, confirmed: fitStore(params.id).confirmedHash === c.config_hash };
    },
  }),
  confirm: endpoint({
    implemented: true,
    method: "POST",
    path: "/api/projects/{id}/model-config/confirm",
    mock: ({ params, body }) => {
      const c = config(params.id);
      if (body.config_hash !== c.config_hash) throw new ApiError("Cấu hình đã thay đổi sau khi bạn mở trang. Hãy tải lại để xem cấu hình mới nhất.", { status: 409 });
      fitStore(params.id).confirmedHash = c.config_hash;
      logActivity({ type: "decision", action: "Xác nhận cấu hình mô hình", project_id: Number(params.id) });
      return { confirmed: true };
    },
  }),
  startFit: endpoint({
    implemented: true,
    method: "POST",
    path: "/api/projects/{id}/fits",
    mock: ({ params, body }) => {
      const c = config(params.id);
      const store = fitStore(params.id);
      if (activeFit(params.id)) throw new ApiError("Dự án đang có một lần fit chạy. Hãy đợi hoặc dừng lần đó trước.", { status: 409 });
      if (store.confirmedHash !== c.config_hash || body.config_hash !== c.config_hash) {
        throw new ApiError("Cấu hình chưa được xác nhận hoặc đã thay đổi. Hãy xác nhận cấu hình rồi bắt đầu fit.", { status: 409 });
      }
      return startFitMock(params.id, body);
    },
  }),
  fits: endpoint({
    implemented: true,
    path: "/api/projects/{id}/fits",
    mock: ({ params }) =>
      [...fitStore(params.id).fits].reverse().map((f) => {
        const job = computeJob(f);
        return { fit_id: f.id, job_id: f.job_id, number: f.number, started_at: job.started_at, elapsed_s: job.elapsed_s, status: job.status, progress: job.progress, has_error: !!f.final?.error, passed: f.final?.diagnostics?.summary.passed ?? null };
      }),
  }),
  runningJob: endpoint({
    implemented: true,
    path: "/api/projects/{id}/jobs",
    mock: ({ params }) => {
      const f = activeFit(params.id);
      return f ? computeJob(f) : null;
    },
  }),
  job: endpoint({
    implemented: true,
    path: "/api/jobs/{id}",
    mock: ({ params }) => {
      const f = findJob(params.id);
      if (!f) throw new ApiError("Không tìm thấy job.", { status: 404 });
      return computeJob(f);
    },
  }),
  cancel: endpoint({
    implemented: true,
    method: "POST",
    path: "/api/jobs/{id}/cancel",
    mock: ({ params }) => {
      const f = findJob(params.id);
      if (!f) throw new ApiError("Không tìm thấy job.", { status: 404 });
      if (f.final || f.cancel_at) throw new ApiError("Job không còn chạy.", { status: 409 });
      f.cancel_at = Date.now();
      return computeJob(f);
    },
  }),
  jobError: endpoint({
    implemented: true,
    path: "/api/jobs/{id}/error",
    mock: ({ params }) => {
      const f = findJob(params.id);
      if (!f?.final?.error) throw new ApiError("Job này không có lỗi.", { status: 404 });
      return f.final.error;
    },
  }),
  diagnostics: endpoint({
    implemented: true,
    path: "/api/fits/{id}/diagnostics",
    mock: ({ params }) => {
      const f = findFit(params.id);
      computeJob(f);
      if (!f?.final?.diagnostics) throw new ApiError("Lần fit này chưa có kết quả chẩn đoán.", { status: 404 });
      return { fit_id: f.id, number: f.number, ...f.final.diagnostics };
    },
  }),
  latestResult: endpoint({
    implemented: true,
    path: "/api/projects/{id}/fits/latest-result",
    mock: ({ params }) => {
      const f = latestResultFit(params.id);
      if (!f) return null;
      const d = f.final.diagnostics;
      return { fit_id: f.id, number: f.number, passed: d.summary.passed, acknowledged_unreliable: d.acknowledged_unreliable };
    },
  }),
  acknowledge: endpoint({
    implemented: true,
    method: "POST",
    path: "/api/fits/{id}/acknowledge-unreliable",
    mock: ({ params }) => {
      const f = findFit(params.id);
      if (!f?.final?.diagnostics) throw new ApiError("Lần fit này chưa có kết quả chẩn đoán.", { status: 404 });
      f.final.diagnostics.acknowledged_unreliable = true;
      logActivity({ type: "decision", action: `Chọn vẫn xem kết quả lần fit #${f.number} dù chẩn đoán chưa đạt (gắn nhãn chưa đáng tin)`, project_id: f.project_id });
      return {};
    },
  }),
};

function startFitMock(projectId, body) {
  const fit = startFit(projectId, body);
  projects[projectId].updated_at = new Date().toISOString();
  return { fit_id: fit.id, job_id: fit.job_id };
}

export function watchJob(jobId, onUpdate) {
  let closed = false;
  let es = null;
  let timer = null;
  const poll = (ms) => {
    const tick = async () => {
      if (closed) return;
      try {
        onUpdate(await modelApi.job({ params: { id: jobId }, background: true }));
      } catch {
      }
      if (!closed) timer = setTimeout(tick, ms);
    };
    tick();
  };
  if (typeof EventSource !== "undefined" && modelApi.job.meta.implemented && apiMockMode !== "on") {
    es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`, { withCredentials: true });
    es.onmessage = (e) => onUpdate(JSON.parse(e.data));
    es.onerror = () => {
      es?.close();
      es = null;
      if (!closed) poll(4000);
    };
  } else {
    poll(1000);
  }
  return () => {
    closed = true;
    es?.close();
    clearTimeout(timer);
  };
}
