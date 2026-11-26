import { ApiError, endpoint } from "./client.js";
import { files, projects } from "./mocks/data.js";
import { logActivity } from "./activity.js";

const withProject = (f) => ({ ...f, project_name: projects[f.project_id]?.name ?? null });

export const filesApi = {
  list: endpoint({
    path: "/api/files",
    implemented: true,
    mock: ({ query }) => {
      const q = (query.q || "").trim().toLowerCase();
      let rows = files.map(withProject);
      if (q) rows = rows.filter((f) => f.name.toLowerCase().includes(q));
      if (query.project) rows = rows.filter((f) => String(f.project_id) === String(query.project));
      rows.sort((a, b) => new Date(b.uploaded_at) - new Date(a.uploaded_at));
      return rows;
    },
  }),
  upload: endpoint({
    method: "POST",
    path: "/api/files",
    implemented: true,
    mock: ({ query, body }) => {
      const name = query?.name ?? body?.name;
      if (!name || !/\.csv$/i.test(name)) throw new ApiError("Chỉ nhận tệp .csv.", { status: 400 });
      const f = {
        id: Math.max(0, ...files.map((x) => x.id)) + 1,
        name,
        uploaded_at: new Date().toISOString(),
        size_bytes: body?.size_bytes ?? body?.size ?? null,
        rows: null,
        cols: null,
        date_from: null,
        date_to: null,
        project_id: null,
        read_ok: true,
        read_error: null,
      };
      files.push(f);
      logActivity({ type: "data", action: `Tải tệp ${f.name}`, project_id: null });
      return withProject(f);
    },
  }),
  download: endpoint({
    path: "/api/files/{id}/download",
    implemented: true,
    responseType: "blob",
    mock: ({ params }) => {
      const f = files.find((x) => String(x.id) === String(params.id));
      if (!f) throw new ApiError("Không tìm thấy tệp.", { status: 404 });
      const csv = ["date,company,revenue,google_spend,meta_spend", "2024-01-01,demo,1000,100,50", "2024-01-02,demo,1200,120,60", ""].join("\n");
      return { blob: new Blob([csv], { type: "text/csv;charset=utf-8" }), filename: f.name };
    },
  }),
  remove: endpoint({
    method: "DELETE",
    path: "/api/files/{id}",
    implemented: true,
    mock: ({ params }) => {
      const i = files.findIndex((f) => String(f.id) === String(params.id));
      if (i < 0) throw new ApiError("Không tìm thấy tệp.", { status: 404 });
      const f = files[i];
      if (f.project_id != null && projects[f.project_id]) {
        throw new ApiError(`Tệp đang được dự án “${projects[f.project_id].name}” dùng. Hãy đổi dự án sang tệp khác trước khi xóa.`, { status: 409 });
      }
      files.splice(i, 1);
      logActivity({ type: "data", action: `Xóa tệp ${f.name}`, project_id: null });
      return {};
    },
  }),
};
