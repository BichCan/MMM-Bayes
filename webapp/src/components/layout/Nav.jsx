import { useEffect } from "react";
import { Link, NavLink, useMatch } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext.jsx";
import { prefetchProps } from "../../lib/prefetch.js";
import { useApi } from "../../hooks/useApi.js";
import { useProject } from "../../hooks/useProject.js";
import { workersApi } from "../../api/projects.js";
import { subscribe } from "../../lib/bus.js";
import { Skeleton } from "../ui/AsyncState.jsx";
import { icons } from "./Icons.jsx";
import { GLOBAL_NAV, PROJECT_STEPS, stepProgress } from "./routes.js";

const WORKER_POLL_BUSY_MS = 5_000;
const WORKER_POLL_IDLE_MS = 30_000;

const itemClass = (active) =>
  `flex items-center gap-2.5 rounded-md px-2.5 py-2 text-label no-underline ${
    active ? "bg-brand-tint text-brand" : "text-ink hover:bg-surface-sunken"
  }`;

function NavLabel({ vi }) {
  return <span className="min-w-0">{vi}</span>;
}

function GlobalLinks() {
  const { user } = useAuth();
  return (
    <div className="flex flex-col gap-0.5">
      {GLOBAL_NAV.map((item) => (
        <NavLink key={item.id} to={item.to} className={({ isActive }) => itemClass(isActive)} {...prefetchProps(item.id)}>
          {icons[item.id]}
          <NavLabel vi={item.vi} />
        </NavLink>
      ))}
      {user?.role === "admin" && (
        <NavLink to="/admin" className={({ isActive }) => `mt-2 border-t border-line pt-3 ${itemClass(isActive)}`}>
          {icons.admin}
          <NavLabel vi="Quản trị" />
        </NavLink>
      )}
    </div>
  );
}

const CHECK = (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <polyline points="20 6 9 17 4 12" />
  </svg>
);

function StepNode({ index, done, current }) {
  const cls = done
    ? `bg-brand text-brand-on ${current ? "ring-[3px] ring-brand/25" : ""}`
    : current
      ? "border-2 border-brand bg-surface-card text-brand"
      : "border border-line-strong bg-surface-page text-ink-secondary";
  return (
    <span className={`relative z-[1] box-border inline-flex h-6 w-6 flex-none items-center justify-center rounded-full text-tiny font-semibold ${cls}`}>
      {done ? CHECK : index + 1}
    </span>
  );
}

function StepMeter({ doneCount, total }) {
  return (
    <div className="flex flex-col gap-1.5 pt-2">
      <div className="flex gap-1" aria-hidden="true">
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={`h-1 flex-1 rounded-full ${i < doneCount ? "bg-brand" : "bg-line"}`} />
        ))}
      </div>
      <span className="text-tiny text-ink-secondary">{doneCount === total ? "Đã xong cả 6 bước" : `Xong ${doneCount} trên ${total} bước`}</span>
    </div>
  );
}

function ProjectLinks({ activeStep }) {
  const projectId = useMatch("/projects/:projectId/*")?.params.projectId;
  const project = useProject(projectId);
  const progress = stepProgress(project.data);
  const company = project.data?.company;

  return (
    <div className="flex flex-col gap-3">
      <Link to="/projects" className="inline-flex items-center gap-1.5 px-2 py-1.5 text-caption text-ink-secondary no-underline hover:text-ink">
        {icons.back}
        Tất cả dự án
      </Link>
      <div className="flex flex-col gap-0.5 px-2">

        {project.status === "ready" ? (
          <>
            <span className="text-[15px] font-semibold leading-[22px] [overflow-wrap:anywhere]">{project.data.name}</span>
            <span className="text-caption text-ink-secondary">{company?.name || "Chưa có hồ sơ doanh nghiệp"}</span>
            {company?.industry && (
              <span className="text-tiny text-ink-muted">
                {company.industry}, {company.subindustry}
              </span>
            )}
            <StepMeter doneCount={PROJECT_STEPS.filter((s) => progress[s.id] === "done").length} total={PROJECT_STEPS.length} />
          </>
        ) : project.status === "error" ? (
          <span className="text-caption text-critical-text">{project.error.message}</span>
        ) : (
          <>
            <Skeleton className="h-5 w-3/4" />
            <Skeleton className="h-4 w-1/2" />
          </>
        )}
      </div>
      <ol aria-label="Các bước của dự án" className="m-0 flex list-none flex-col p-0">
        {PROJECT_STEPS.map((step, i) => {
          const current = step.id === activeStep;
          const done = progress[step.id] === "done";
          const last = i === PROJECT_STEPS.length - 1;
          return (
            <li key={step.id} className="relative pb-1">
              {!last && <span aria-hidden="true" className={`absolute bottom-0 left-[21px] top-[30px] w-[2px] rounded-full ${done ? "bg-brand" : "bg-line"}`} />}
              <Link
                to={`/projects/${projectId}/${step.path}`}
                {...prefetchProps(step.path, projectId)}
                aria-current={current ? "step" : undefined}
                className={`flex items-center gap-3 rounded-md px-2.5 py-2 text-label no-underline ${current ? "bg-surface-card font-semibold text-ink" : "text-ink-secondary hover:bg-surface-sunken hover:text-ink"}`}
              >
                <StepNode index={i} done={done} current={current} />
                <NavLabel vi={step.vi} />
                <span className="sr-only">{done ? " (đã xong)" : " (chưa xong)"}</span>
              </Link>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function WorkerStatus() {
  const workers = useApi((opts) => workersApi.status(opts), [], { background: true });
  const { reload } = workers;
  const busy = workers.status === "ready" && workers.data.running_jobs + (workers.data.queued_jobs ?? 0) > 0;
  useEffect(() => {
    const id = setInterval(() => { if (!document.hidden) reload(); }, busy ? WORKER_POLL_BUSY_MS : WORKER_POLL_IDLE_MS);
    const off = subscribe("worker", () => { reload(); });
    return () => {
      clearInterval(id);
      off();
    };
  }, [busy, reload]);
  const offline = workers.status === "error" || (workers.status === "ready" && workers.data.backend !== "online");
  if (!busy && !offline) return <div className="mt-auto" role="status" />;

  if (offline) {
    return (
      <div role="status" className="mt-auto flex items-start gap-2.5 rounded-md border border-critical-text/25 bg-critical-bg px-3 py-2.5">
        <span aria-hidden="true" className="mt-[5px] h-2 w-2 shrink-0 rounded-full bg-critical-dot" />
        <span className="flex flex-col gap-0.5">
          <span className="text-caption font-semibold text-critical-text">Mất kết nối máy chủ</span>
          <span className="text-tiny text-ink-secondary">Đang thử kết nối lại…</span>
        </span>
      </div>
    );
  }

  const { running_jobs: running, queued_jobs: queued } = workers.data;
  const detail = [running > 0 && `${running} đang chạy`, queued > 0 && `${queued} đang chờ`].filter(Boolean).join(", ");
  return (
    <div role="status" className="mt-auto overflow-hidden rounded-md border border-line bg-surface-card">
      <div className="flex items-start gap-2.5 px-3 py-2.5">
        <span aria-hidden="true" className="live-dot mt-[5px] text-brand" />
        <span className="flex flex-col gap-0.5">
          <span className="text-caption font-semibold text-ink">Đang huấn luyện mô hình</span>
          <span className="text-tiny text-ink-muted">{detail}</span>
        </span>
      </div>
      <div aria-hidden="true" className="live-track"><span /></div>
    </div>
  );
}

export default function Nav({ mode = "global", active }) {
  return (
    <nav
      aria-label="Điều hướng chính"
      className="box-border flex w-full flex-col gap-4 border-r border-line bg-surface-page px-3 pb-5 pt-4 text-ink lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto"
    >
      <Link to="/overview" className="flex h-10 items-center gap-2.5 px-2 text-ink no-underline">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-brand">{icons.logo}</span>
        <span className="text-[16px] font-semibold leading-[22px] tracking-[-0.01em]">BayesMix</span>
      </Link>
      {mode === "project" ? <ProjectLinks activeStep={active} /> : <GlobalLinks />}
      <WorkerStatus />
    </nav>
  );
}
