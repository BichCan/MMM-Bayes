import { Link } from "react-router-dom";
import AppShell, { PageHeader } from "../components/layout/AppShell.jsx";
import { icons } from "../components/layout/Icons.jsx";
import { projectStepUrl, stepLabel } from "../components/layout/routes.js";
import { AsyncView, EmptyState, ErrorState, Skeleton } from "../components/ui/AsyncState.jsx";
import StatusPill from "../components/ui/StatusPill.jsx";
import { activityApi } from "../api/activity.js";
import { overviewApi } from "../api/overview.js";
import { projectsApi } from "../api/projects.js";
import { useApi } from "../hooks/useApi.js";
import { formatTime, relativeTime } from "../lib/format.js";

function Kpi({ label, value, children }) {
  return (
    <div className="card flex flex-col gap-1.5 p-5">
      <span className="text-caption text-ink-secondary">{label}</span>
      <span className="font-mono text-metric">{value}</span>
      {children}
    </div>
  );
}

function KpiRow({ query }) {
  if (query.status === "loading" || query.status === "idle") {
    return (
      <section aria-label="Chỉ số chính" className="readout grid-cols-[repeat(auto-fit,minmax(170px,1fr))]">
        {Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-[110px]" />)}
      </section>
    );
  }
  if (query.status === "error") return <ErrorState error={query.error} onRetry={query.reload} title="Không tải được chỉ số" />;
  const o = query.data;
  const attention = o.needs_attention.data_warnings + o.needs_attention.errors;
  const parts = [
    o.by_status.completed && `${o.by_status.completed} hoàn tất`,
    o.by_status.processing && `${o.by_status.processing} đang xử lý`,
    o.by_status.draft && `${o.by_status.draft} nháp`,
    o.by_status.warning && `${o.by_status.warning} cần xem cảnh báo`,
    o.by_status.error && `${o.by_status.error} lỗi`,
  ].filter(Boolean);
  return (
    <section aria-label="Chỉ số chính" className="readout grid-cols-[repeat(auto-fit,minmax(170px,1fr))]">
      <Kpi label="Dự án" value={o.projects_total}>
        <span className="text-caption text-ink-muted">{parts.join(", ") || "chưa có dự án"}</span>
      </Kpi>
      <Kpi label="Dự án có kết quả đáng tin" value={`${o.trusted_projects} / ${o.projects_total}`}>
        <span className="text-caption text-ink-muted">chẩn đoán đạt mọi ngưỡng</span>
      </Kpi>
      <Kpi label="Lần fit đang chạy" value={o.running_fits}>
        {o.running_fit_project ? (
          <Link to={`/projects/${o.running_fit_project.id}/model`} className="text-caption">
            {o.running_fit_project.name}: đã chạy {Math.round(o.running_fit_project.progress * 100)}%
          </Link>
        ) : (
          <span className="text-caption text-ink-muted">không có</span>
        )}
      </Kpi>
      <Kpi label="Cần bạn xử lý" value={attention}>
        {attention > 0 ? (
          <span className="text-caption text-warning-text">
            {o.needs_attention.data_warnings} cảnh báo dữ liệu, {o.needs_attention.errors} lỗi
          </span>
        ) : (
          <span className="text-caption text-ink-muted">không có việc tồn đọng</span>
        )}
      </Kpi>
    </section>
  );
}

export default function OverviewPage() {
  const overview = useApi((o) => overviewApi.get(o), []);
  const recent = useApi((o) => projectsApi.list({ ...o, query: { limit: 5 } }), [], { isEmpty: (d) => d.items.length === 0 });
  const logs = useApi((o) => activityApi.list({ ...o, query: { limit: 6 } }), []);

  return (
    <AppShell crumbs={[{ label: "Tổng quan" }]}>
      <PageHeader
        title="Tổng quan"
        description="Tình trạng các dự án MMM trên máy này."
        actions={
          <Link to="/projects" className="btn btn-primary">
            {icons.plus}
            Tạo dự án
          </Link>
        }
      />

      <KpiRow query={overview} />

      <div className="flex flex-wrap items-start gap-4">
        <section className="card flex min-w-0 flex-[3_1_560px] flex-col p-0">
          <div className="flex items-center justify-between px-6 pb-3 pt-5">
            <h2 className="m-0 text-section-title">Dự án gần đây</h2>
            <Link to="/projects" className="text-label">Xem tất cả</Link>
          </div>
          <div className="px-6 pb-5">
            <AsyncView
              query={recent}
              empty={<EmptyState title="Chưa có dự án" description="Tạo dự án đầu tiên để bắt đầu." action={<Link to="/projects" className="btn btn-primary">Tạo dự án</Link>} />}
            >
              {(data) => (
                <div className="-mx-6 overflow-x-auto">
                  <table className="w-full min-w-[560px] border-collapse">
                    <thead>
                      <tr>
                        <th className="th pl-6">Tên dự án</th>
                        <th className="th">Bước hiện tại</th>
                        <th className="th">Trạng thái</th>
                        <th className="th pr-6">Cập nhật</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.items.map((p) => (
                        <tr key={p.id}>
                          <td className="td pl-6">
                            <Link to={projectStepUrl(p)} className="font-medium">{p.name}</Link>
                            <div className="text-caption text-ink-muted">
                              {p.company ? `${p.company.name}, ${p.company.subindustry}` : "chưa có dữ liệu"}
                            </div>
                          </td>
                          <td className="td text-ink-secondary">{stepLabel(p.current_step)}</td>
                          <td className="td"><StatusPill status={p.status} /></td>
                          <td className="td pr-6 text-caption text-ink-muted">{relativeTime(p.updated_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </AsyncView>
          </div>
        </section>

        <section className="card flex min-w-0 flex-[2_1_360px] flex-col gap-3">
          <div className="flex items-center justify-between">
            <h2 className="m-0 text-section-title">Nhật ký hoạt động</h2>
            <Link to="/activity" className="text-label">Xem tất cả</Link>
          </div>
          <AsyncView query={logs} empty={<EmptyState title="Chưa có hoạt động" description="Các thao tác của bạn sẽ được ghi lại ở đây." />}>
            {(rows) => (
              <ol className="m-0 flex list-none flex-col p-0">
                {rows.map((a) => (
                  <li key={a.id} className="flex gap-3 border-t border-line py-2.5">
                    <span className="w-11 flex-none font-mono text-caption text-ink-muted">{formatTime(a.at)}</span>
                    <span className="text-data">
                      {a.action}
                      {a.project_name && <span className="text-ink-secondary">, {a.project_name}</span>}
                    </span>
                  </li>
                ))}
              </ol>
            )}
          </AsyncView>
        </section>
      </div>
    </AppShell>
  );
}
