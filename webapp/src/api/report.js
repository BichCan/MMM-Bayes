import { apiMockMode, ApiError, endpoint } from "./client.js";
import { logActivity } from "./activity.js";
import { projects } from "./mocks/data.js";
import { findFit } from "./mocks/model.js";
import { decomposition, fitMeta, fitVsActual, periodOf, responseCurves, roiTable, summary } from "./mocks/report.js";

function need(value, fitId) {
  if (!value) throw new ApiError(`Lần fit ${fitId} chưa có kết quả để báo cáo.`, { status: 404 });
  return value;
}

function rangeOf(period) {
  const year = /^y(\d{4})$/.exec(period ?? "")?.[1];
  return year ? { from: `${year}-01-01`, to: `${year}-12-31` } : {};
}

const withRange = (call) => (o = {}) => {
  const { period, ...rest } = o.query ?? {};
  return call({ ...o, query: { ...rest, ...rangeOf(period), ...(apiMockMode === "on" ? { period } : {}) } });
};

const raw = {
  meta: endpoint({ implemented: true, path: "/api/fits/{id}", mock: ({ params }) => need(fitMeta(params.id), params.id) }),
  summary: endpoint({ implemented: true, path: "/api/fits/{id}/summary", mock: ({ params, query }) => need(summary(params.id, periodOf(query)), params.id) }),
  fitVsActual: endpoint({ implemented: true, path: "/api/fits/{id}/fit-vs-actual", mock: ({ params, query }) => need(fitVsActual(params.id, periodOf(query)), params.id) }),
  decomposition: endpoint({ implemented: true, path: "/api/fits/{id}/decomposition", mock: ({ params, query }) => need(decomposition(params.id, periodOf(query)), params.id) }),
  roi: endpoint({ implemented: true, path: "/api/fits/{id}/roi", mock: ({ params, query }) => need(roiTable(params.id, periodOf(query)), params.id) }),
  responseCurves: endpoint({ implemented: true, path: "/api/fits/{id}/response-curves", mock: ({ params, query }) => need(responseCurves(params.id, periodOf(query)), params.id) }),
  complete: endpoint({
    method: "POST",
    implemented: true,
    path: "/api/projects/{id}/report/complete",
    mock: ({ params }) => {
      const p = projects[params.id];
      if (p) {
        p.current_step = "optimization";
        p.updated_at = new Date().toISOString();
      }
      return { ok: true };
    },
  }),
  exportReport: endpoint({
    implemented: true,
    path: "/api/fits/{id}/report",
    responseType: "blob",
    mock: ({ params }) => {
      const fit = findFit(params.id);
      logActivity({ type: "export", action: `Yêu cầu xuất báo cáo lần fit #${fit?.number} (PDF)`, project_id: fit?.project_id });
      throw new ApiError("Bản giả lập không tạo được PDF; hãy nối backend thật.", { status: 501 });
    },
  }),
};

export const reportApi = Object.fromEntries(Object.entries(raw).map(([k, fn]) => [k, withRange(fn)]));
