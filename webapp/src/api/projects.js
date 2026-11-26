import { ApiError, endpoint } from "./client.js";
import { companyProfiles, hierarchyCatalog, newCompanyProfile, projects, STEP_ORDER, workersStatus } from "./mocks/data.js";
import { logActivity } from "./activity.js";

function findSub(industryId, subId) {
  const ind = hierarchyCatalog.industries.find((i) => i.id === industryId);
  return { ind, sub: ind?.subindustries.find((s) => s.id === subId) };
}

function summary(p) {
  return { ...p, step_index: STEP_ORDER.indexOf(p.current_step) + 1 };
}

export const projectsApi = {
  list: endpoint({
    path: "/api/projects",
    implemented: true,
    mock: ({ query }) => {
      const q = (query.q || "").trim().toLowerCase();
      let rows = Object.values(projects).map(summary);
      if (q) rows = rows.filter((p) => p.name.toLowerCase().includes(q));
      if (query.status) rows = rows.filter((p) => p.status === query.status);
      if (query.step) rows = rows.filter((p) => p.current_step === query.step);
      rows.sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at));
      return { items: query.limit ? rows.slice(0, Number(query.limit)) : rows, total: rows.length };
    },
  }),
  create: endpoint({
    method: "POST",
    path: "/api/projects",
    implemented: true,
    mock: ({ body }) => {
      const name = body?.name?.trim();
      if (!name) throw new ApiError("Hãy nhập tên dự án.", { status: 400 });
      const id = Math.max(0, ...Object.keys(projects).map(Number)) + 1;
      const project = { id, name, description: body.description?.trim() || "", status: "draft", current_step: "upload", company: null, updated_at: new Date().toISOString() };
      projects[id] = project;
      companyProfiles[id] = newCompanyProfile();
      logActivity({ type: "data", action: `Tạo dự án “${name}”`, project_id: id });
      return summary(project);
    },
  }),
  remove: endpoint({
    method: "DELETE",
    path: "/api/projects/{id}",
    implemented: true,
    mock: ({ params }) => {
      const p = projects[params.id];
      if (!p) throw new ApiError("Không tìm thấy dự án.", { status: 404 });
      delete projects[params.id];
      delete companyProfiles[params.id];
      logActivity({ type: "data", action: `Xóa dự án “${p.name}”`, project_id: null });
      return {};
    },
  }),
  get: endpoint({
    path: "/api/projects/{id}",
    implemented: true,
    mock: ({ params }) => {
      const p = projects[params.id];
      if (!p) throw new ApiError("Không tìm thấy dự án.", { status: 404 });
      return p;
    },
  }),
  update: endpoint({
    method: "PUT",
    path: "/api/projects/{id}",
    implemented: true,
    mock: ({ params, body }) => {
      const p = projects[params.id];
      if (!p) throw new ApiError("Không tìm thấy dự án.", { status: 404 });
      const next = { ...p, updated_at: new Date().toISOString() };
      if (body?.name !== undefined && body.name !== null) {
        const name = String(body.name).trim();
        if (!name) throw new ApiError("Tên dự án không được để trống.", { status: 400 });
        if (name.length > 255) throw new ApiError("Tên dự án dài quá 255 ký tự.", { status: 400 });
        next.name = name;
      }
      if (body?.description !== undefined && body.description !== null) next.description = String(body.description).trim();
      projects[params.id] = next;
      if (next.name !== p.name) logActivity({ type: "data", action: `Đổi tên dự án “${p.name}” thành “${next.name}”`, project_id: Number(params.id) });
      return next;
    },
  }),
  getCompanyProfile: endpoint({
    path: "/api/projects/{id}/company-profile",
    implemented: true,
    mock: ({ params }) => companyProfiles[params.id] ?? newCompanyProfile(),
  }),
  putCompanyProfile: endpoint({
    method: "PUT",
    path: "/api/projects/{id}/company-profile",
    implemented: true,
    mock: ({ params, body }) => {
      const missing = [];
      if (!body.name?.trim()) missing.push("Tên doanh nghiệp");
      if (!body.industry_id) missing.push("Ngành");
      if (body.industry_id === "__new__" && !body.new_industry_name?.trim()) missing.push("Tên ngành mới");
      if (!body.subindustry_id) missing.push("Ngành phụ");
      if (body.subindustry_id === "__new__" && !body.new_subindustry_name?.trim()) missing.push("Tên ngành phụ mới");
      if (!body.currency) missing.push("Tiền tệ");
      if (missing.length) throw new ApiError(`Thiếu trường bắt buộc: ${missing.join(", ")}.`, { status: 400 });

      if (body.industry_id === "__new__" && body.subindustry_id !== "__new__") throw new ApiError("Ngành mới chưa có ngành phụ nào: hãy nhập tên ngành phụ mới.", { status: 400 });
      let industryId = body.industry_id;
      if (industryId === "__new__") {
        const name = body.new_industry_name.trim();
        const dup = hierarchyCatalog.industries.find((i) => i.name.toLowerCase() === name.toLowerCase());
        industryId = dup?.id ?? `ind-${Date.now()}`;
        if (!dup) hierarchyCatalog.industries.push({ id: industryId, name, subindustries: [] });
      }
      const { ind, sub } = findSub(industryId, body.subindustry_id);
      const prior_source = sub
        ? { type: "subindustry", n_companies: sub.n_companies, model_version: hierarchyCatalog.model_version }
        : { type: "industry_only", industry: ind?.name ?? "" };
      const saved = { ...body, industry_id: industryId, new_industry_name: "", saved_at: new Date().toISOString(), prior_source };
      companyProfiles[params.id] = saved;
      if (projects[params.id]) {
        projects[params.id].company = {
          name: body.name,
          industry: ind?.name ?? "",
          subindustry: sub?.name ?? body.new_subindustry_name,
        };
        projects[params.id].updated_at = saved.saved_at;
        logActivity({
          type: "data",
          action: `Lưu hồ sơ doanh nghiệp: ${ind?.name ?? ""} › ${sub?.name ?? body.new_subindustry_name}`,
          project_id: Number(params.id),
        });
      }
      return saved;
    },
  }),
};

export const hierarchyApi = {
  catalog: endpoint({ path: "/api/hierarchy/catalog", implemented: true, mock: () => hierarchyCatalog }),
};

export const workersApi = {
  status: endpoint({ path: "/api/workers/status", implemented: true, mock: () => workersStatus }),
};
