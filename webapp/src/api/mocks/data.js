export const hierarchyCatalog = {
  model_version: "chưa có mô hình nền",
  industries: [
    {
      id: "apparel",
      name: "Apparel",
      subindustries: [
        { id: "athletic-apparel", name: "Athletic Apparel", n_companies: 3 },
        { id: "clothing-accessories", name: "Clothing Accessories", n_companies: 3 },
        { id: "womens-clothing", name: "Women's Clothing", n_companies: 3 },
        { id: "footwear", name: "Footwear", n_companies: 2 },
      ],
    },
    {
      id: "beauty-fitness",
      name: "Beauty & Fitness",
      subindustries: [
        { id: "face-body-care", name: "Face & Body Care", n_companies: 8 },
        { id: "spas-beauty", name: "Spas & Beauty Services", n_companies: 2 },
        { id: "hair-care", name: "Hair Care", n_companies: 1 },
      ],
    },
    {
      id: "food-drink",
      name: "Food & Drink",
      subindustries: [
        { id: "beverages", name: "Beverages", n_companies: 4 },
        { id: "food", name: "Food", n_companies: 3 },
      ],
    },
    {
      id: "home-garden",
      name: "Home & Garden",
      subindustries: [
        { id: "home-interior-decor", name: "Home & Interior Decor", n_companies: 3 },
        { id: "home-improvement", name: "Home Improvement", n_companies: 3 },
        { id: "nursery-playroom", name: "Nursery & Playroom", n_companies: 3 },
        { id: "kitchen-dining", name: "Kitchen & Dining", n_companies: 2 },
      ],
    },
  ],
  currencies: ["GBP", "USD", "EUR", "AUD", "CAD", "VND"],
};

const ago = (minutes) => new Date(Date.now() - minutes * 60_000).toISOString();

export const STEP_ORDER = ["upload", "quality", "features", "modeling", "reporting", "optimization"];

export const projects = {
  1: {
    id: 1,
    name: "Retail MMM",
    description: "Dữ liệu 2024–2025, ba kênh Meta, Google, TikTok",
    status: "processing",
    current_step: "reporting",
    company: { name: "Mẫu Retail Co.", industry: "Apparel", subindustry: "Athletic Apparel" },
    updated_at: ago(12),
  },
  2: {
    id: 2,
    name: "Thử nghiệm làm đẹp",
    description: "Bản chạy thử để so sánh cùng ngành",
    status: "completed",
    current_step: "optimization",
    company: { name: "Mẫu Beauty Co.", industry: "Beauty & Fitness", subindustry: "Face & Body Care" },
    updated_at: ago(60 * 26),
  },
  3: {
    id: 3,
    name: "Dự án mới",
    description: "",
    status: "draft",
    current_step: "upload",
    company: null,
    updated_at: ago(60 * 24 * 5),
  },
};

const emptyProfile = {
  name: "",
  industry_id: "",
  subindustry_id: "",
  new_subindustry_name: "",
  currency: "",
  saved_at: null,
  prior_source: null,
};

export const companyProfiles = {
  1: { ...emptyProfile, name: "Mẫu Retail Co.", industry_id: "apparel", subindustry_id: "athletic-apparel", currency: "GBP", saved_at: ago(60 * 30), prior_source: { type: "subindustry", n_companies: 3, model_version: "chưa có mô hình nền" } },
  2: { ...emptyProfile, name: "Mẫu Beauty Co.", industry_id: "beauty-fitness", subindustry_id: "face-body-care", currency: "GBP", saved_at: ago(60 * 80), prior_source: { type: "subindustry", n_companies: 8, model_version: "chưa có mô hình nền" } },
  3: { ...emptyProfile },
};
export const newCompanyProfile = () => ({ ...emptyProfile });

export const files = [
  { id: 1, name: "retail_daily_v2.csv", uploaded_at: ago(60 * 30), size_bytes: 2_412_000, rows: 21_840, cols: 14, date_from: "2024-01-01", date_to: "2025-12-31", project_id: 1, read_ok: true, read_error: null },
  { id: 2, name: "retail_daily_v1.csv", uploaded_at: ago(60 * 24 * 9), size_bytes: 1_980_000, rows: 19_470, cols: 13, date_from: "2024-01-01", date_to: "2025-09-30", project_id: null, read_ok: true, read_error: null },
  { id: 3, name: "beauty_daily.csv", uploaded_at: ago(60 * 80), size_bytes: 3_104_000, rows: 28_105, cols: 14, date_from: "2024-02-01", date_to: "2025-11-30", project_id: 2, read_ok: true, read_error: null },
  { id: 4, name: "export_ads.csv", uploaded_at: ago(60 * 24 * 3), size_bytes: 48_000, rows: null, cols: null, date_from: null, date_to: null, project_id: null, read_ok: false, read_error: "Tệp không phải mã hoá UTF-8 (byte 0xE9 tại vị trí 1432)." },
];

export const activity = [
  { id: 1, at: ago(8), type: "fit", action: "Bắt đầu fit", detail: "Cấu hình #3, đã xác nhận trước khi chạy", project_id: 1, result: "running" },
  { id: 2, at: ago(14), type: "decision", action: "Xác nhận cấu hình mô hình", detail: null, project_id: 1, result: "saved" },
  { id: 3, at: ago(95), type: "decision", action: "Gán “Ra mắt sản phẩm” cho ngày gai 10/04/2024", detail: null, project_id: 1, result: "saved" },
  { id: 4, at: ago(130), type: "decision", action: "Bỏ qua ngày gai 17/08/2025 (không phải sự kiện)", detail: null, project_id: 1, result: "saved" },
  { id: 5, at: ago(60 * 26), type: "data", action: "Xác nhận giả định NA → 0 cho Google PMax (214 ngày)", detail: null, project_id: 1, result: "saved" },
  { id: 6, at: ago(60 * 27), type: "fit", action: "Fit thất bại", detail: "ValueError: Bad initial energy, check model specification.", project_id: 2, result: "error" },
  { id: 7, at: ago(60 * 30), type: "data", action: "Lưu hồ sơ doanh nghiệp: Apparel › Athletic Apparel", detail: null, project_id: 1, result: "saved" },
  { id: 8, at: ago(60 * 30 + 1), type: "data", action: "Tải tệp retail_daily_v2.csv và ánh xạ 14 cột", detail: null, project_id: 1, result: "saved" },
  { id: 9, at: ago(60 * 80), type: "export", action: "Xuất báo cáo kết quả (CSV)", detail: null, project_id: 2, result: "saved" },
];

export const settings = {
  account: { full_name: "Người dùng thử", email: "demo@mmm.local" },
  system: { data_dir: "C:\Users\Admin\Downloads\MMM\data", parallel_fits: 1, browser_notifications: true, number_format: "vi" },
  model_defaults: { rhat_max: 1.01, ess_min: 400, divergences_max: 0, hdi_prob: 0.94 },
};

export const workersStatus = {
  backend: "online",
  running_jobs: 0,
  queued_jobs: 0,
  max_parallel_jobs: 1,
};
