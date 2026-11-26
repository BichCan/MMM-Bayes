import { lazy } from "react";
import { icons } from "../../components/layout/Icons.jsx";


export const ADMIN_MODULES = [
  {
    key: "overview",
    label: "Tổng quan",
    description: "Số người dùng, prior, hàm biến đổi đang bật và hàng đợi fit.",
    icon: icons.overview,
    path: "",
    Component: lazy(() => import("./AdminOverviewPage.jsx")),
  },
  {
    key: "users",
    label: "Người dùng",
    description: "Tìm, lọc tài khoản; cấp hoặc rút quyền admin; khóa hoặc mở tài khoản.",
    icon: icons.users,
    path: "users",
    Component: lazy(() => import("./users/UsersPage.jsx")),
  },
  {
    key: "priors",
    label: "Prior",
    description: "Phân loại và danh mục prior, xem trước phân phối, nhập CSV prior học được.",
    icon: icons.prior,
    path: "priors",
    Component: lazy(() => import("./priors/PriorsPage.jsx")),
  },
  {
    key: "transforms",
    label: "Hàm biến đổi",
    description: "Adstock và bão hòa: bật, tắt, đặt mặc định, gán prior cho tham số.",
    icon: icons.transform,
    path: "transforms",
    Component: lazy(() => import("./transforms/TransformsPage.jsx")),
  },
  {
    key: "sampler",
    label: "Lấy mẫu",
    description: "Bộ cấu hình sampler: số chain, warmup, draws, target_accept.",
    icon: icons.sampler,
    path: "sampler",
    Component: lazy(() => import("./sampler/SamplerPage.jsx")),
  },
  {
    key: "audit",
    label: "Nhật ký",
    description: "Ai sửa gì, lúc nào, giá trị trước và sau.",
    icon: icons.audit,
    path: "audit",
    Component: lazy(() => import("./audit/AuditPage.jsx")),
  },
];

export const moduleUrl = (mod) => (mod.path ? `/admin/${mod.path}` : "/admin");

export function moduleOf(pathname) {
  const seg = pathname.replace(/^\/admin\/?/, "").split("/")[0];
  return ADMIN_MODULES.find((m) => m.path === seg) ?? ADMIN_MODULES[0];
}
