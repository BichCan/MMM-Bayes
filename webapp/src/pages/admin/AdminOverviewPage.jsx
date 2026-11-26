import { Link } from "react-router-dom";
import { adminApi } from "../../api/admin.js";
import { ErrorState, ReadoutSkeleton } from "../../components/ui/AsyncState.jsx";
import { useApi } from "../../hooks/useApi.js";
import { formatInt } from "../../lib/format.js";
import { ADMIN_MODULES, moduleUrl } from "./modules.js";
import { AdminHeader } from "./ui.jsx";

function Metric({ label, value, to, children }) {
  return (
    <div className="card flex flex-col gap-1.5 p-5">
      <span className="text-caption text-ink-secondary">{to ? <Link to={to} className="text-ink-secondary">{label}</Link> : label}</span>
      <span className="font-mono text-metric">{value}</span>
      <span className="text-caption text-ink-muted">{children}</span>
    </div>
  );
}

function Readout({ query }) {
  if (query.status === "loading" || query.status === "idle") return <ReadoutSkeleton items={4} label="Đang tải số liệu quản trị" />;
  if (query.status === "error") return <ErrorState error={query.error} onRetry={query.reload} title="Không tải được số liệu" />;
  const { users, priors, transforms, jobs } = query.data;
  return (
    <section aria-label="Số liệu quản trị" className="readout grid-cols-[repeat(auto-fit,minmax(190px,1fr))]">
      <Metric label="Người dùng" value={formatInt(users.total)} to="/admin/users">
        {formatInt(users.admins)} admin, {formatInt(users.locked)} đang khóa
      </Metric>
      <Metric label="Prior đang dùng" value={formatInt(priors.active)} to="/admin/priors">
        {priors.draft > 0 ? `${formatInt(priors.draft)} bản nháp chưa bật` : "không có bản nháp"}
      </Metric>
      <Metric label="Hàm biến đổi đang bật" value={`${formatInt(transforms.enabled)} / ${formatInt(transforms.total)}`} to="/admin/transforms">
        adstock và bão hòa
      </Metric>
      <Metric label="Hàng đợi fit" value={formatInt(jobs.queued + jobs.running)}>
        {formatInt(jobs.running)} đang chạy, {formatInt(jobs.queued)} đang chờ
        {jobs.failed_24h > 0 && <span className="text-critical-text">, {formatInt(jobs.failed_24h)} lỗi trong 24 giờ</span>}
      </Metric>
    </section>
  );
}

export default function AdminOverviewPage() {
  const overview = useApi((o) => adminApi.overview(o), []);
  return (
    <>
      <AdminHeader title="Quản trị" description="Danh mục prior, hàm biến đổi và bộ lấy mẫu ở đây chỉ áp dụng cho các lần fit mới; lần fit cũ giữ nguyên cấu hình đã chụp." />
      <Readout query={overview} />
      <section className="card flex flex-col p-0">
        <h2 className="m-0 px-6 pb-2 pt-5 text-section-title">Các mục quản trị</h2>
        <ul className="m-0 list-none p-0">
          {ADMIN_MODULES.filter((m) => m.path).map((m) => (
            <li key={m.key} className="border-t border-line">
              <Link to={moduleUrl(m)} className="flex items-center gap-3 px-6 py-3 text-ink no-underline hover:bg-surface-sunken">
                <span className="text-ink-secondary">{m.icon}</span>
                <span className="w-36 flex-none text-label">{m.label}</span>
                <span className="min-w-0 text-data text-ink-secondary">{m.description}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
