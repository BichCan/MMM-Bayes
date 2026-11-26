export const GLOBAL_NAV = [
  { id: "overview", vi: "Tổng quan", en: "Overview", to: "/overview" },
  { id: "projects", vi: "Dự án", en: "Projects", to: "/projects" },
  { id: "files", vi: "Tệp dữ liệu", en: "Files", to: "/files" },
  { id: "activity", vi: "Hoạt động", en: "Activity", to: "/activity" },
  { id: "settings", vi: "Cài đặt", en: "Settings", to: "/settings" },
];

export const PROJECT_STEPS = [
  { id: "upload", vi: "Tải dữ liệu & ánh xạ", en: "Upload & Mapping", path: "upload" },
  { id: "quality", vi: "Chất lượng dữ liệu", en: "Data Quality", path: "quality" },
  { id: "features", vi: "Tạo đặc trưng", en: "Feature Engineering", path: "features" },
  { id: "modeling", vi: "Huấn luyện mô hình", en: "Modeling", path: "model" },
  { id: "reporting", vi: "Báo cáo", en: "Reporting", path: "report" },
  { id: "optimization", vi: "Tối ưu ngân sách", en: "Optimization", path: "optimize" },
];

export const PROJECT_STATUS = {
  draft: { short: "Nháp", label: "Nháp", text: "#43524f", bg: "#e4eae8" },
  processing: { short: "Đang xử lý", label: "Đang xử lý", text: "#0e5e5a", bg: "#dcecea" },
  warning: { short: "Cần xem cảnh báo", label: "Cần xem cảnh báo", text: "#8a5a00", bg: "#fff8e8" },
  completed: { short: "Hoàn tất", label: "Hoàn tất", text: "#006300", bg: "#eef6ee" },
  error: { short: "Lỗi", label: "Lỗi", text: "#b42318", bg: "#fdf0ee" },
};

export function projectStepUrl(project) {
  const step = PROJECT_STEPS.find((s) => s.id === project.current_step) ?? PROJECT_STEPS[0];
  return `/projects/${project.id}/${step.path}`;
}

export function stepLabel(stepId) {
  const i = PROJECT_STEPS.findIndex((s) => s.id === stepId);
  return i < 0 ? "—" : `${i + 1}. ${PROJECT_STEPS[i].vi}`;
}

export function stepProgress(project) {
  const current = PROJECT_STEPS.findIndex((s) => s.id === project?.current_step);
  return Object.fromEntries(PROJECT_STEPS.map((s, i) => [s.id, project?.steps?.[s.id] === "done" || (current >= 0 && i < current) ? "done" : "todo"]));
}

export function stepPath(stepId) {
  return PROJECT_STEPS.find((s) => s.id === stepId)?.path ?? stepId;
}
