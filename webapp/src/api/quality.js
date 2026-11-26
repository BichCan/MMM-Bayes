import { ApiError, endpoint } from "./client.js";
import { projects } from "./mocks/data.js";
import { datasetOfProject } from "./mocks/datasets.js";
import {
  applyPatch,
  channelLabel,
  colStats,
  issueRowIds,
  missingSummary,
  NUMERIC_COLS,
  outliers,
  planAction,
  qualityState,
  reliability,
  sortedRows,
  structuralIssues,
  undoPatch,
} from "./mocks/quality.js";
import { logActivity } from "./activity.js";

const PAGE_SIZE = 50;

function state(projectId) {
  const s = qualityState(projectId);
  if (!s) throw new ApiError("Dự án chưa có tập dữ liệu. Hãy chọn tệp ở Bước 1.", { status: 404 });
  return s;
}

function touch(projectId) {
  const p = projects[projectId];
  if (p) p.updated_at = new Date().toISOString();
}

function record(s, projectId, patch, summary, scope = {}) {
  const action = { id: s.nextActionId++, at: new Date().toISOString(), summary, patch, scope };
  s.actions.unshift(action);
  touch(projectId);
  logActivity({ type: "data", action: summary, project_id: Number(projectId) });
  return action;
}

const publicAction = ({ id, at, summary }) => ({ id, at, summary });

export const qualityApi = {
  run: endpoint({
    method: "POST",
    path: "/api/projects/{id}/quality/run",
    implemented: true,
    mock: ({ params }) => {
      const p = projects[params.id];
      const d = datasetOfProject(params.id);
      if (!p || !d?.mapping.saved_at) throw new ApiError("Hãy lưu ánh xạ cột trước khi kiểm tra chất lượng.", { status: 400 });
      p.current_step = "quality";
      p.updated_at = new Date().toISOString();
      logActivity({ type: "data", action: "Chạy kiểm tra chất lượng dữ liệu", project_id: Number(params.id) });
      return { ok: true };
    },
  }),

  complete: endpoint({
    method: "POST",
    path: "/api/projects/{id}/quality/complete",
    implemented: true,
    mock: ({ params }) => {
      const s = state(params.id);
      if (structuralIssues(s).length) throw new ApiError("Còn lỗi cấu trúc, chưa thể tiếp tục.", { status: 409 });
      const p = projects[params.id];
      p.current_step = "features";
      p.updated_at = new Date().toISOString();
      return { ok: true, warnings: [] };
    },
  }),
  structural: endpoint({
    path: "/api/projects/{id}/quality/structural",
    implemented: true,
    mock: ({ params }) => {
      const s = state(params.id);
      return structuralIssues(s).map((i) => ({ ...i, label: i.col ? channelLabel(s.dataset, i.col) : null }));
    },
  }),
  reliability: endpoint({ path: "/api/projects/{id}/quality/reliability", implemented: true, mock: ({ params }) => reliability(state(params.id)) }),
  missing: endpoint({
    path: "/api/projects/{id}/quality/missing",
    implemented: true,
    mock: ({ params }) => {
      const s = state(params.id);
      return missingSummary(s).map((m) => ({ ...m, label: m.col ? channelLabel(s.dataset, m.col) : "Ngày bị thiếu" }));
    },
  }),
  outliers: endpoint({
    path: "/api/projects/{id}/quality/outliers",
    implemented: true,
    mock: ({ params, query }) => {
      const s = state(params.id);
      const kept = new Set(s.actions.flatMap((a) => a.scope?.kept ?? []));
      return outliers(s, { method: query.method || "iqr", k: Number(query.k) || 3 })
        .filter((o) => !kept.has(`${o.row_id}:${o.col}`))
        .map((o) => ({ ...o, label: channelLabel(s.dataset, o.col) }));
    },
  }),
  actions: endpoint({ path: "/api/projects/{id}/quality/actions", implemented: true, mock: ({ params }) => state(params.id).actions.map((a, i) => ({ ...publicAction(a), undoable: i === 0 })) }),

  act: endpoint({
    method: "POST",
    path: "/api/projects/{id}/quality/actions",
    implemented: true,
    mock: ({ params, body }) => {
      const s = state(params.id);
      let plan;
      try {
        plan = planAction(s, body);
      } catch (err) {
        throw new ApiError(err.message, { status: 400 });
      }
      const result = { summary: plan.summary, affected_cells: plan.affected_cells, affected_rows: plan.affected_rows };
      if (body.dry_run) return result;
      if (body.type !== "keep" && !plan.affected_cells && !plan.affected_rows) throw new ApiError("Thao tác này không thay đổi ô nào.", { status: 400 });
      applyPatch(s, plan.patch);
      const kept = body.type === "keep" ? (body.cells || []).map((c) => `${c.row_id}:${c.col}`) : undefined;
      const action = record(s, params.id, plan.patch, plan.summary, { columns: body.columns, kept });
      return { ...result, action_id: action.id };
    },
  }),
  undo: endpoint({
    method: "POST",
    path: "/api/projects/{id}/quality/actions/{aid}/undo",
    implemented: true,
    mock: ({ params }) => {
      const s = state(params.id);
      const i = s.actions.findIndex((a) => String(a.id) === String(params.aid));
      if (i < 0) throw new ApiError("Không tìm thấy thao tác.", { status: 404 });
      if (i > 0) throw new ApiError("Chỉ hoàn tác được thao tác gần nhất. Hãy hoàn tác lần lượt từ thao tác mới nhất.", { status: 409 });
      const [a] = s.actions.splice(i, 1);
      undoPatch(s, a.patch);
      touch(params.id);
      logActivity({ type: "decision", action: `Hoàn tác: ${a.summary}`, project_id: Number(params.id) });
      return {};
    },
  }),

  data: endpoint({
    path: "/api/projects/{id}/data",
    implemented: true,
    mock: ({ params, query }) => {
      const s = state(params.id);
      const ids = issueRowIds(s);
      const filter = query.filter || "all";
      const q = (query.q || "").trim();
      let rows = sortedRows(s);
      const flags = (r) => ({ structural: ids.structural.has(r.id), missing: ids.missing.has(r.id), outlier: ids.outlier.has(r.id) });
      if (filter === "issues") rows = rows.filter((r) => ids.structural.has(r.id) || ids.missing.has(r.id) || ids.outlier.has(r.id));
      if (filter === "missing") rows = rows.filter((r) => ids.missing.has(r.id));
      if (filter === "outliers") rows = rows.filter((r) => ids.outlier.has(r.id));
      if (q) rows = rows.filter((r) => r.date.includes(q) || `${r.date.slice(8, 10)}/${r.date.slice(5, 7)}/${r.date.slice(0, 4)}`.includes(q));
      let page = Math.max(1, Number(query.page) || 1);
      if (query.focus) {
        const at = rows.findIndex((r) => String(r.id) === String(query.focus));
        if (at >= 0) page = Math.floor(at / PAGE_SIZE) + 1;
      }
      const dataset = s.dataset;
      return {
        total: rows.length,
        stats: Object.fromEntries(NUMERIC_COLS.map((c) => [c, Object.fromEntries(Object.entries(colStats(s, c)).map(([k, v]) => [k, Math.round(v * 100) / 100]))])),
        page,
        page_size: PAGE_SIZE,
        columns: [
          { key: "date", label: "Ngày", kind: "date" },
          ...NUMERIC_COLS.map((c) => ({ key: c, label: channelLabel(dataset, c), kind: c === "revenue" ? "revenue" : "spend" })),
        ],
        rows: rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((r) => ({ ...r, flags: flags(r) })),
      };
    },
  }),
  patchCells: endpoint({
    method: "PATCH",
    path: "/api/projects/{id}/data/cells",
    implemented: true,
    mock: ({ params, body }) => {
      const s = state(params.id);
      const cells = (body.cells || []).map((c) => {
        const row = s.rows.find((r) => r.id === c.row_id);
        if (!row) throw new ApiError(`Không tìm thấy dòng ${c.row_id}.`, { status: 404 });
        const v = c.value === "" || c.value == null ? null : Number(String(c.value).replace(",", "."));
        if (v !== null && Number.isNaN(v)) throw new ApiError(`Giá trị “${c.value}” không phải số.`, { status: 400 });
        return { row_id: c.row_id, col: c.col, before: row[c.col] ?? null, after: v };
      });
      const deleted = s.rows.filter((r) => (body.delete_row_ids || []).includes(r.id)).map((r) => ({ ...r }));
      if (!cells.length && !deleted.length) throw new ApiError("Không có thay đổi nào để lưu.", { status: 400 });
      const patch = { cells, deleted: deleted, inserted: [] };
      applyPatch(s, patch);
      const parts = [cells.length && `sửa ${cells.length} ô`, deleted.length && `xóa ${deleted.length} dòng`].filter(Boolean).join(", ");
      const action = record(s, params.id, patch, `Sửa thủ công trong bảng dữ liệu: ${parts}`);
      return { action_id: action.id, summary: action.summary };
    },
  }),
};
