import { endpoint } from "./client.js";
import { mockSessionUser } from "./auth.js";
import { workersStatus } from "./mocks/data.js";
import * as m from "./mocks/admin.js";
import { DISTRIBUTIONS } from "./mocks/distributions.js";


function sessionUser() {
  const u = mockSessionUser() ?? { id: 0, email: "demo@mmm.local" };
  const row = m.adminState.users.find((x) => x.id === u.id);
  if (row && u.email) row.email = u.email;
  return u;
}

const IMPLEMENTED = true;
const get = (path, mock) => endpoint({ path, implemented: IMPLEMENTED, mock });
const send = (method, path, mock) => endpoint({ method, path, implemented: IMPLEMENTED, mock });

export const adminApi = {
  overview: get("/api/admin/overview", () => m.overview(workersStatus)),

  users: {
    list: get("/api/admin/users", ({ query }) => { sessionUser(); return m.listUsers(query); }),
    update: send("PATCH", "/api/admin/users/{id}", ({ params, body }) => m.patchUser(params.id, body, sessionUser())),
  },

  distributions: get("/api/admin/distributions", () => DISTRIBUTIONS),

  categories: {
    list: get("/api/admin/prior-categories", () => m.listCategories()),
    create: send("POST", "/api/admin/prior-categories", ({ body }) => m.createCategory(body, sessionUser())),
    update: send("PUT", "/api/admin/prior-categories/{id}", ({ params, body }) => m.updateCategory(params.id, body, sessionUser())),
    remove: send("DELETE", "/api/admin/prior-categories/{id}", ({ params }) => m.deleteCategory(params.id, sessionUser())),
  },

  priors: {
    list: get("/api/admin/priors", ({ query }) => m.listPriors(query)),
    get: get("/api/admin/priors/{id}", ({ params }) => m.getPrior(params.id)),
    create: send("POST", "/api/admin/priors", ({ body }) => m.createPrior(body, sessionUser())),
    update: send("PUT", "/api/admin/priors/{id}", ({ params, body }) => m.updatePrior(params.id, body, sessionUser())),
    remove: send("DELETE", "/api/admin/priors/{id}", ({ params }) => m.deletePrior(params.id, sessionUser())),
    preview: send("POST", "/api/admin/priors/preview", ({ body }) => m.previewPrior(body)),
    import: send("POST", "/api/admin/priors/import", ({ body }) => m.importPriors(body, sessionUser())),
  },

  transforms: {
    list: get("/api/admin/transforms", () => m.listTransforms()),
    create: send("POST", "/api/admin/transforms", ({ body }) => m.createTransform(body, sessionUser())),
    update: send("PUT", "/api/admin/transforms/{id}", ({ params, body }) => m.updateTransform(params.id, body, sessionUser())),
    remove: send("DELETE", "/api/admin/transforms/{id}", ({ params }) => m.deleteTransform(params.id, sessionUser())),
  },

  samplers: {
    list: get("/api/admin/sampler-profiles", () => m.listSamplers()),
    create: send("POST", "/api/admin/sampler-profiles", ({ body }) => m.createSampler(body, sessionUser())),
    update: send("PUT", "/api/admin/sampler-profiles/{id}", ({ params, body }) => m.updateSampler(params.id, body, sessionUser())),
    remove: send("DELETE", "/api/admin/sampler-profiles/{id}", ({ params }) => m.deleteSampler(params.id, sessionUser())),
  },

  audit: get("/api/admin/audit", ({ query }) => m.listAudit(query)),
};

export const PRIOR_SCOPES = { global: "Toàn cục", industry: "Theo ngành", channel: "Theo kênh", industry_channel: "Ngành và kênh" };
export const PRIOR_SOURCES = { default: "Mặc định", learned: "Học được", manual: "Tự nhập" };
export const PRIOR_STATUSES = { active: "Đang dùng", draft: "Nháp", archived: "Lưu trữ" };
export const TRANSFORM_KINDS = { adstock: "Adstock", saturation: "Bão hòa" };
export const AUDIT_ENTITIES = { user: "Người dùng", prior: "Prior", prior_category: "Phân loại prior", transform: "Hàm biến đổi", sampler_profile: "Bộ lấy mẫu" };
export const AUDIT_ACTIONS = {
  create: "Tạo", update: "Sửa", delete: "Xóa", import: "Nhập CSV",
  grant_admin: "Cấp quyền admin", revoke_admin: "Rút quyền admin", lock: "Khóa tài khoản", unlock: "Mở khóa",
};
