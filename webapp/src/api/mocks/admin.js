import { ApiError } from "../client.js";
import { densityOf, paramsError } from "./distributions.js";

const now = () => new Date().toISOString();
const daysAgo = (d, h = 0) => new Date(Date.now() - d * 86_400_000 - h * 3_600_000).toISOString();
const conflict = (msg) => new ApiError(msg, { status: 409 });
const notFound = (what) => new ApiError(`Không tìm thấy ${what}.`, { status: 404 });
const invalid = (msg, status = 422) => new ApiError(msg, { status });

let seq = 1000;
const nextId = () => (seq += 1);


const NAMES = ["Nguyễn Văn An", "Trần Thị Bình", "Lê Minh Châu", "Phạm Quốc Dũng", "Hoàng Thu Hà", "Vũ Đức Hải", "Đặng Mai Hương",
  "Bùi Gia Khánh", "Đỗ Thanh Lan", "Hồ Ngọc Linh", "Ngô Bảo Long", "Dương Thùy Mai", "Lý Hoàng Nam", "Phan Thảo Nhi", "Trịnh Quang Phúc",
  "Mai Anh Quân", "Tạ Minh Sơn", "Cao Bích Thảo", "Lâm Tuấn Tú", "Châu Hải Yến", "Kiều Văn Vinh", "Quách Ngọc Xuân"];

export const adminState = {
  users: [
    { id: 0, email: "demo@mmm.local", full_name: "Người dùng thử", role: "admin", is_active: true, is_verified: true, created_at: daysAgo(120), last_login_at: now(), project_count: 4 },
    { id: 1, email: "lead@mmm.local", full_name: "Trưởng nhóm phân tích", role: "admin", is_active: true, is_verified: true, created_at: daysAgo(200), last_login_at: daysAgo(1), project_count: 9 },
    ...NAMES.map((name, i) => ({
      id: i + 2,
      email: `user${i + 2}@example.com`,
      full_name: name,
      role: "user",
      is_active: i % 7 !== 3,
      is_verified: i % 5 !== 1,
      created_at: daysAgo(90 - i * 3),
      last_login_at: i % 6 === 5 ? null : daysAgo(i % 9, i),
      project_count: (i * 3) % 7,
    })),
  ],
  categories: [
    { id: 1, code: "roi", name: "ROI kênh", description: "Prior cho ROI của từng kênh quảng cáo." },
    { id: 2, code: "adstock", name: "Adstock", description: "Tham số tác động trễ." },
    { id: 3, code: "saturation", name: "Bão hòa", description: "Tham số đường cong bão hòa." },
    { id: 4, code: "baseline", name: "Nền", description: "Hệ số chặn và xu hướng." },
    { id: 5, code: "noise", name: "Nhiễu", description: "Độ lệch chuẩn của sai số quan sát." },
  ],
  priors: [],
  transforms: [],
  samplers: [
    { id: 1, code: "standard", name: "Chuẩn", chains: 4, warmup: 1000, draws: 1000, target_accept: 0.99, cores: "auto", compile_mode: "NUMBA", is_default: true },
    { id: 2, code: "fast", name: "Nhanh (chạy thử)", chains: 2, warmup: 200, draws: 200, target_accept: 0.9, cores: "auto", compile_mode: "NUMBA", is_default: false },
  ],
  audit: [],
};

const ENGINE = [
  { kind: "adstock", code: "geometric", params: ["alpha"] },
  { kind: "adstock", code: "weibull", params: ["shape", "scale"] },
  { kind: "adstock", code: "delayed", params: ["alpha", "theta"] },
  { kind: "saturation", code: "hill", params: ["ec", "slope"] },
  { kind: "saturation", code: "logistic", params: ["lam"] },
];

function seedPrior(code, name, categoryId, target, distribution, params, extra = {}) {
  const p = {
    id: nextId(), code, name, category_id: categoryId, target, distribution, params,
    scope: "global", industry: null, channel: null, source: "default", status: "active", description: "",
    created_by: "demo@mmm.local", updated_by: "demo@mmm.local", created_at: daysAgo(60), updated_at: daysAgo(60), ...extra,
  };
  adminState.priors.push(p);
  return p;
}

const pGeoAlpha = seedPrior("adstock.geometric.alpha", "Tốc độ giữ tác động (geometric)", 2, "adstock.geometric.alpha", "Beta", { alpha: 2, beta: 2 });
const pWeiShape = seedPrior("adstock.weibull.shape", "Hình dạng Weibull", 2, "adstock.weibull.shape", "Gamma", { alpha: 2, beta: 1 });
const pWeiScale = seedPrior("adstock.weibull.scale", "Thang Weibull", 2, "adstock.weibull.scale", "Gamma", { alpha: 2, beta: 0.5 });
const pHillEc = seedPrior("saturation.hill.ec", "Điểm nửa bão hòa (Hill)", 3, "saturation.hill.ec", "Beta", { alpha: 2, beta: 2 });
const pHillSlope = seedPrior("saturation.hill.slope", "Độ dốc (Hill)", 3, "saturation.hill.slope", "Gamma", { alpha: 3, beta: 2 });
const pLogLam = seedPrior("saturation.logistic.lam", "Tham số lambda (Logistic)", 3, "saturation.logistic.lam", "Gamma", { alpha: 3, beta: 1 });
seedPrior("roi.default", "ROI mặc định", 1, "roi", "LogNormal", { mu: 0.9163, sigma: 0.8 }, { description: "Dùng khi không có prior học được cho kênh." });
seedPrior("baseline.intercept", "Hệ số chặn", 4, "intercept", "Normal", { mu: 0.5, sigma: 0.5 });
seedPrior("baseline.trend", "Xu hướng", 4, "trend", "Normal", { mu: 0, sigma: 0.3 });
seedPrior("noise.sigma", "Độ lệch chuẩn nhiễu", 5, "sigma", "HalfNormal", { sigma: 1 }, { status: "draft", source: "manual" });
[
  ["Apparel", "google_pmax", 1.1845, 1.1243],
  ["Apparel", "google_display", 0.7003, 1.2634],
  ["Apparel", "meta_facebook", 0.95, 1.05],
  ["Beauty & Fitness", "google_search", 1.32, 0.98],
  ["Food & Drink", "tiktok", 0.41, 1.3],
].forEach(([industry, channel, mu, sigma]) => {
  seedPrior(`learned.roi.${industry.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.${channel}`, `ROI ${channel}, ${industry}`, 1, "roi", "LogNormal", { mu, sigma },
    { scope: "industry_channel", industry, channel, source: "learned", created_at: daysAgo(10), updated_at: daysAgo(10) });
});

const param = (name, label, prior) => ({ name, label, prior_id: prior.id });
adminState.transforms = [
  { id: 1, kind: "adstock", code: "geometric", name: "Geometric", formula: "w(l) = alpha^l", description: "Tác động giảm dần ngay từ ngày chi.", params: [param("alpha", "Tốc độ giữ", pGeoAlpha)], is_enabled: true, is_default: true, sort_order: 1 },
  { id: 2, kind: "adstock", code: "weibull", name: "Weibull", formula: "w(l) = Weibull pdf(l; shape, scale)", description: "Có thể đạt đỉnh sau vài ngày rồi giảm.", params: [param("shape", "Hình dạng", pWeiShape), param("scale", "Thang", pWeiScale)], is_enabled: true, is_default: false, sort_order: 2 },
  { id: 3, kind: "saturation", code: "hill", name: "Hill", formula: "f(x) = x^s / (x^s + ec^s)", description: "Đường cong chữ S.", params: [param("ec", "Điểm nửa bão hòa", pHillEc), param("slope", "Độ dốc", pHillSlope)], is_enabled: true, is_default: true, sort_order: 1 },
  { id: 4, kind: "saturation", code: "logistic", name: "Logistic", formula: "f(x) = (1 - e^(-lam x)) / (1 + e^(-lam x))", description: "Tăng nhanh rồi phẳng dần.", params: [param("lam", "Lambda", pLogLam)], is_enabled: true, is_default: false, sort_order: 2 },
];
const USAGE = { geometric: 5, weibull: 2, hill: 6, logistic: 0 };


function currentEmail(sessionUser) {
  return sessionUser?.email ?? "demo@mmm.local";
}

function audit(sessionUser, action, entity, entityId, before, after) {
  adminState.audit.unshift({
    id: nextId(), at: now(), user: { id: sessionUser?.id ?? 0, email: currentEmail(sessionUser) },
    action, entity, entity_id: entityId, before: before ?? null, after: after ?? null,
  });
}
adminState.audit.push(
  { id: nextId(), at: daysAgo(1, 2), user: { id: 1, email: "lead@mmm.local" }, action: "update", entity: "prior", entity_id: pHillSlope.id, before: { params: { alpha: 2, beta: 2 } }, after: { params: { alpha: 3, beta: 2 } } },
  { id: nextId(), at: daysAgo(3), user: { id: 1, email: "lead@mmm.local" }, action: "grant_admin", entity: "user", entity_id: 0, before: { role: "user" }, after: { role: "admin" } },
  { id: nextId(), at: daysAgo(9), user: { id: 1, email: "lead@mmm.local" }, action: "import", entity: "prior", entity_id: null, before: null, after: { created: 5, updated: 0 } },
);


const paginate = (rows, query, fallbackSize) => {
  const page = Math.max(1, Number(query.page) || 1);
  const size = Math.max(1, Number(query.page_size) || fallbackSize);
  return { items: rows.slice((page - 1) * size, page * size), total: rows.length, page, page_size: size };
};
const has = (text, q) => String(text ?? "").toLowerCase().includes(q);

function findOr404(list, id, what) {
  const item = list.find((x) => String(x.id) === String(id));
  if (!item) throw notFound(what);
  return item;
}


export function overview(workers) {
  const { users, priors, transforms } = adminState;
  return {
    users: { total: users.length, admins: users.filter((u) => u.role === "admin").length, locked: users.filter((u) => !u.is_active).length },
    priors: { active: priors.filter((p) => p.status === "active").length, draft: priors.filter((p) => p.status === "draft").length },
    transforms: { enabled: transforms.filter((t) => t.is_enabled).length, total: transforms.length },
    jobs: { queued: workers?.queued_jobs ?? 0, running: workers?.running_jobs ?? 0, failed_24h: 1 },
  };
}


export function listUsers(query) {
  const q = (query.q || "").trim().toLowerCase();
  const rows = adminState.users.filter((u) =>
    (!q || has(u.email, q) || has(u.full_name, q))
    && (!query.role || u.role === query.role)
    && (!query.status || (query.status === "locked" ? !u.is_active : u.is_active)));
  return paginate(rows, query, 20);
}

export function patchUser(id, body, sessionUser) {
  const user = findOr404(adminState.users, id, "người dùng");
  const self = String(user.id) === String(sessionUser?.id ?? 0);
  if (body.role !== undefined && body.role !== user.role) {
    if (!["user", "admin"].includes(body.role)) throw invalid("Vai trò không hợp lệ.");
    if (self && body.role !== "admin") throw conflict("Không thể tự rút quyền admin của chính mình.");
    if (body.role === "user" && adminState.users.filter((u) => u.role === "admin").length <= 1) throw conflict("Không thể rút quyền admin cuối cùng.");
  }
  if (body.is_active === false && self) throw conflict("Không thể tự khóa tài khoản của chính mình.");
  const before = { role: user.role, is_active: user.is_active };
  if (body.role !== undefined) user.role = body.role;
  if (body.is_active !== undefined) user.is_active = !!body.is_active;
  const after = { role: user.role, is_active: user.is_active };
  if (before.role !== after.role) audit(sessionUser, after.role === "admin" ? "grant_admin" : "revoke_admin", "user", user.id, { role: before.role }, { role: after.role });
  if (before.is_active !== after.is_active) audit(sessionUser, after.is_active ? "unlock" : "lock", "user", user.id, { is_active: before.is_active }, { is_active: after.is_active });
  return { user };
}


const categoryView = (c) => ({ ...c, prior_count: adminState.priors.filter((p) => p.category_id === c.id).length });

export const listCategories = () => adminState.categories.map(categoryView);

export function createCategory(body, sessionUser) {
  const code = (body.code || "").trim();
  if (!code || !(body.name || "").trim()) throw invalid("Cần mã và tên phân loại.");
  if (adminState.categories.some((c) => c.code === code)) throw conflict(`Mã phân loại "${code}" đã tồn tại.`);
  const c = { id: nextId(), code, name: body.name.trim(), description: body.description || "" };
  adminState.categories.push(c);
  audit(sessionUser, "create", "prior_category", c.id, null, c);
  return { category: categoryView(c) };
}

export function updateCategory(id, body, sessionUser) {
  const c = findOr404(adminState.categories, id, "phân loại");
  if (!(body.name || "").trim()) throw invalid("Tên phân loại không được để trống.");
  const before = { ...c };
  Object.assign(c, { name: body.name.trim(), description: body.description || "" });
  audit(sessionUser, "update", "prior_category", c.id, before, { ...c });
  return { category: categoryView(c) };
}

export function deleteCategory(id, sessionUser) {
  const c = findOr404(adminState.categories, id, "phân loại");
  const count = categoryView(c).prior_count;
  if (count > 0) throw conflict(`Còn ${count} prior thuộc phân loại này. Hãy chuyển chúng sang loại khác trước khi xóa.`);
  adminState.categories = adminState.categories.filter((x) => x !== c);
  audit(sessionUser, "delete", "prior_category", c.id, c, null);
  return {};
}


function usedBy(prior) {
  return adminState.transforms.filter((t) => t.params.some((p) => p.prior_id === prior.id)).map((t) => ({ kind: t.kind, code: t.code }));
}

function priorView(p) {
  const cat = adminState.categories.find((c) => c.id === p.category_id);
  const { summary } = densityOf(p.distribution, p.params);
  const { category_id: _omit, ...rest } = p;
  return {
    ...rest,
    category: cat ? { id: cat.id, code: cat.code, name: cat.name } : null,
    summary: { median: summary.median, hdi_low: summary.hdi_low, hdi_high: summary.hdi_high },
    used_by: usedBy(p),
  };
}

export function listPriors(query) {
  const q = (query.q || "").trim().toLowerCase();
  const rows = adminState.priors.filter((p) =>
    (!q || has(p.code, q) || has(p.name, q) || has(p.target, q) || has(p.channel, q) || has(p.industry, q))
    && (!query.category_id || String(p.category_id) === String(query.category_id))
    && (!query.status || p.status === query.status)
    && (!query.source || p.source === query.source)
    && (!query.scope || p.scope === query.scope));
  const page = paginate(rows, query, 50);
  return { ...page, items: page.items.map(priorView) };
}

export const getPrior = (id) => ({ prior: priorView(findOr404(adminState.priors, id, "prior")) });

const SCOPES = ["global", "industry", "channel", "industry_channel"];

function validatePrior(body) {
  if (!(body.name || "").trim()) throw invalid("Tên prior không được để trống.");
  if (!adminState.categories.some((c) => String(c.id) === String(body.category_id))) throw invalid("Phân loại không hợp lệ.");
  if (!(body.target || "").trim()) throw invalid("Cần tham số áp dụng (target).");
  const err = paramsError(body.distribution, body.params);
  if (err) throw invalid(err);
  if (!SCOPES.includes(body.scope)) throw invalid("Phạm vi không hợp lệ.");
  if (["industry", "industry_channel"].includes(body.scope) && !body.industry) throw invalid("Phạm vi theo ngành cần ghi ngành.");
  if (["channel", "industry_channel"].includes(body.scope) && !body.channel) throw invalid("Phạm vi theo kênh cần ghi kênh.");
}

function priorFields(body) {
  const needsIndustry = ["industry", "industry_channel"].includes(body.scope);
  const needsChannel = ["channel", "industry_channel"].includes(body.scope);
  return {
    name: body.name.trim(), category_id: Number(body.category_id), target: body.target.trim(), distribution: body.distribution, params: body.params,
    scope: body.scope, industry: needsIndustry ? body.industry : null, channel: needsChannel ? body.channel : null,
    source: body.source || "manual", status: body.status || "draft", description: body.description || "",
  };
}

export function createPrior(body, sessionUser) {
  const code = (body.code || "").trim();
  if (!code) throw invalid("Mã prior không được để trống.");
  if (adminState.priors.some((p) => p.code === code)) throw conflict(`Mã prior "${code}" đã tồn tại.`);
  validatePrior(body);
  const email = currentEmail(sessionUser);
  const p = { id: nextId(), code, ...priorFields(body), created_by: email, updated_by: email, created_at: now(), updated_at: now() };
  adminState.priors.push(p);
  audit(sessionUser, "create", "prior", p.id, null, { code, ...priorFields(body) });
  return { prior: priorView(p) };
}

export function updatePrior(id, body, sessionUser) {
  const p = findOr404(adminState.priors, id, "prior");
  validatePrior(body);
  const before = priorFields(p);
  Object.assign(p, priorFields(body), { updated_by: currentEmail(sessionUser), updated_at: now() });
  audit(sessionUser, "update", "prior", p.id, before, priorFields(p));
  return { prior: priorView(p) };
}

export function deletePrior(id, sessionUser) {
  const p = findOr404(adminState.priors, id, "prior");
  const users = usedBy(p);
  if (users.length) throw conflict(`Prior đang được hàm ${users.map((u) => u.code).join(", ")} dùng. Hãy chuyển sang lưu trữ thay vì xóa.`);
  adminState.priors = adminState.priors.filter((x) => x !== p);
  audit(sessionUser, "delete", "prior", p.id, priorFields(p), null);
  return {};
}

export function previewPrior(body) {
  const err = paramsError(body.distribution, body.params);
  if (err) throw invalid(err);
  return densityOf(body.distribution, body.params);
}

export async function importPriors(form, sessionUser) {
  const file = form instanceof FormData ? form.get("file") : null;
  if (!file || typeof file.text !== "function") throw invalid("Hãy chọn tệp CSV.", 400);
  const lines = (await file.text()).split(/\r?\n/).filter((l) => l.trim());
  const header = (lines.shift() || "").split(",").map((h) => h.trim());
  const col = (name) => header.indexOf(name);
  if (["industry", "channel", "mu_log", "sd_log"].some((h) => col(h) < 0)) throw invalid("Tệp thiếu cột industry, channel, mu_log hoặc sd_log.", 400);
  const result = { created: 0, updated: 0, errors: [] };
  lines.forEach((line, i) => {
    const cells = line.split(",");
    const industry = cells[col("industry")]?.trim();
    const channel = cells[col("channel")]?.trim();
    const mu = Number(cells[col("mu_log")]);
    const sigma = Number(cells[col("sd_log")]);
    if (!industry || !channel || !Number.isFinite(mu) || !(sigma > 0)) {
      result.errors.push(`Dòng ${i + 2}: thiếu ngành, kênh hoặc mu_log, sd_log không hợp lệ.`);
      return;
    }
    const code = `learned.roi.${industry.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.${channel}`;
    const existing = adminState.priors.find((p) => p.code === code);
    if (existing) {
      Object.assign(existing, { params: { mu, sigma }, updated_by: currentEmail(sessionUser), updated_at: now() });
      result.updated += 1;
    } else {
      seedPrior(code, `ROI ${channel}, ${industry}`, 1, "roi", "LogNormal", { mu, sigma },
        { scope: "industry_channel", industry, channel, source: "learned", created_by: currentEmail(sessionUser), updated_by: currentEmail(sessionUser), created_at: now(), updated_at: now() });
      result.created += 1;
    }
  });
  audit(sessionUser, "import", "prior", null, null, { created: result.created, updated: result.updated, errors: result.errors.length });
  return result;
}


function transformView(t) {
  const priorOf = (pid) => {
    const p = adminState.priors.find((x) => x.id === pid);
    return p ? { id: p.id, code: p.code, name: p.name, distribution: p.distribution, params: p.params } : null;
  };
  return {
    ...t,
    params: t.params.map((p) => ({ name: p.name, label: p.label, prior: priorOf(p.prior_id) })),
    in_engine: ENGINE.some((e) => e.kind === t.kind && e.code === t.code),
    usage_count: USAGE[t.code] ?? 0,
  };
}

export function listTransforms() {
  const sorted = [...adminState.transforms].sort((a, b) => a.kind.localeCompare(b.kind) || a.sort_order - b.sort_order);
  return {
    items: sorted.map(transformView),
    available_in_engine: ENGINE.filter((e) => !adminState.transforms.some((t) => t.kind === e.kind && t.code === e.code)),
  };
}

const cleanParams = (params) => (params || []).map((p) => ({ name: p.name, label: p.label || p.name, prior_id: p.prior_id ? Number(p.prior_id) : null }));

export function createTransform(body, sessionUser) {
  const engine = ENGINE.find((e) => e.kind === body.kind && e.code === body.code);
  if (!engine) throw invalid(`Hàm "${body.code}" chưa có trong engine.`, 400);
  if (adminState.transforms.some((t) => t.kind === body.kind && t.code === body.code)) throw conflict("Hàm này đã có trong danh mục.");
  if (!(body.name || "").trim()) throw invalid("Tên hàm không được để trống.");
  const sameKind = adminState.transforms.filter((t) => t.kind === body.kind);
  const t = {
    id: nextId(), kind: body.kind, code: body.code, name: body.name.trim(), formula: body.formula || "", description: body.description || "",
    params: cleanParams(body.params), is_enabled: false, is_default: false, sort_order: sameKind.length + 1,
  };
  adminState.transforms.push(t);
  audit(sessionUser, "create", "transform", t.id, null, { ...t });
  return { transform: transformView(t) };
}

export function updateTransform(id, body, sessionUser) {
  const t = findOr404(adminState.transforms, id, "hàm biến đổi");
  if (!(body.name || "").trim()) throw invalid("Tên hàm không được để trống.");
  const enabled = !!body.is_enabled;
  const makeDefault = !!body.is_default;
  if (!enabled && (t.is_default || makeDefault)) throw conflict("Không thể tắt hàm mặc định. Hãy đặt hàm khác làm mặc định trước.");
  const othersEnabled = adminState.transforms.filter((x) => x.kind === t.kind && x !== t && x.is_enabled).length;
  if (!enabled && t.is_enabled && othersEnabled === 0) throw conflict("Không thể tắt hàm cuối cùng đang bật của nhóm này.");
  const before = { ...t, params: t.params.map((p) => ({ ...p })) };
  if (makeDefault) adminState.transforms.forEach((x) => { if (x.kind === t.kind) x.is_default = false; });
  Object.assign(t, {
    name: body.name.trim(), formula: body.formula ?? t.formula, description: body.description ?? t.description,
    params: cleanParams(body.params), is_enabled: enabled, is_default: makeDefault || (t.is_default && body.is_default !== false),
    sort_order: Number(body.sort_order) || t.sort_order,
  });
  audit(sessionUser, "update", "transform", t.id, before, { ...t });
  return { transform: transformView(t) };
}

export function deleteTransform(id, sessionUser) {
  const t = findOr404(adminState.transforms, id, "hàm biến đổi");
  if (t.is_default) throw conflict("Không thể xóa hàm đang là mặc định.");
  if ((USAGE[t.code] ?? 0) > 0) throw conflict(`Có ${USAGE[t.code]} dự án đang dùng hàm này. Hãy tắt hàm thay vì xóa.`);
  adminState.transforms = adminState.transforms.filter((x) => x !== t);
  audit(sessionUser, "delete", "transform", t.id, { ...t }, null);
  return {};
}

export function transformOptions() {
  const pick = (kind) => adminState.transforms
    .filter((t) => t.kind === kind && t.is_enabled)
    .sort((a, b) => a.sort_order - b.sort_order)
    .map((t) => ({ code: t.code, name: t.name }));
  return { adstock: pick("adstock"), saturation: pick("saturation") };
}


function validateSampler(body) {
  const int = (v) => Number.isInteger(v);
  if (!(body.name || "").trim()) throw invalid("Tên bộ cấu hình không được để trống.");
  if (!(int(body.chains) && body.chains >= 1 && body.chains <= 8)) throw invalid("Số chain phải là số nguyên từ 1 đến 8.");
  if (!(int(body.warmup) && body.warmup >= 50 && body.warmup <= 10000)) throw invalid("Warmup phải là số nguyên từ 50 đến 10000.");
  if (!(int(body.draws) && body.draws >= 50 && body.draws <= 10000)) throw invalid("Draws phải là số nguyên từ 50 đến 10000.");
  if (!(body.target_accept >= 0.5 && body.target_accept <= 0.999)) throw invalid("target_accept phải từ 0,5 đến 0,999.");
  if (!(body.cores === "auto" || (int(body.cores) && body.cores >= 1 && body.cores <= 64))) throw invalid("cores phải là \"auto\" hoặc số nguyên từ 1 đến 64.");
  if (!(body.compile_mode === null || body.compile_mode === "NUMBA")) throw invalid("compile_mode phải để trống hoặc là NUMBA.");
}

const samplerFields = (b) => ({
  name: b.name.trim(), chains: b.chains, warmup: b.warmup, draws: b.draws, target_accept: b.target_accept, cores: b.cores, compile_mode: b.compile_mode,
});

export const listSamplers = () => adminState.samplers.map((s) => ({ ...s }));

export function createSampler(body, sessionUser) {
  const code = (body.code || "").trim();
  if (!code) throw invalid("Mã bộ cấu hình không được để trống.");
  if (adminState.samplers.some((s) => s.code === code)) throw conflict(`Mã "${code}" đã tồn tại.`);
  validateSampler(body);
  if (body.is_default) adminState.samplers.forEach((s) => { s.is_default = false; });
  const s = { id: nextId(), code, ...samplerFields(body), is_default: !!body.is_default };
  adminState.samplers.push(s);
  audit(sessionUser, "create", "sampler_profile", s.id, null, { ...s });
  return { profile: { ...s } };
}

export function updateSampler(id, body, sessionUser) {
  const s = findOr404(adminState.samplers, id, "bộ cấu hình");
  validateSampler(body);
  if (s.is_default && body.is_default === false) throw conflict("Phải luôn có một bộ mặc định. Hãy đặt bộ khác làm mặc định.");
  const before = { ...s };
  if (body.is_default) adminState.samplers.forEach((x) => { x.is_default = false; });
  Object.assign(s, samplerFields(body), { is_default: !!body.is_default || s.is_default });
  audit(sessionUser, "update", "sampler_profile", s.id, before, { ...s });
  return { profile: { ...s } };
}

export function deleteSampler(id, sessionUser) {
  const s = findOr404(adminState.samplers, id, "bộ cấu hình");
  if (s.is_default) throw conflict("Không thể xóa bộ cấu hình mặc định.");
  adminState.samplers = adminState.samplers.filter((x) => x !== s);
  audit(sessionUser, "delete", "sampler_profile", s.id, { ...s }, null);
  return {};
}


export function listAudit(query) {
  const rows = adminState.audit.filter((a) => !query.entity || a.entity === query.entity);
  return paginate(rows, query, 50);
}
