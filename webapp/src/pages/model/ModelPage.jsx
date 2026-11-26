import { icons } from "../../components/layout/Icons.jsx";
import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import AppShell, { PageHeader } from "../../components/layout/AppShell.jsx";
import { AsyncView } from "../../components/ui/AsyncState.jsx";
import { datasetsApi } from "../../api/datasets.js";
import { isTerminal, modelApi, watchJob } from "../../api/model.js";
import { settingsApi } from "../../api/settings.js";
import TabBar from "../../components/ui/TabBar.jsx";
import { useApi, useRefreshGroup } from "../../hooks/useApi.js";
import { emit } from "../../lib/bus.js";
import { isProjectMissing, useProject } from "../../hooks/useProject.js";
import ConfirmTab from "./ConfirmTab.jsx";
import DiagTab from "./DiagTab.jsx";
import FitTab from "./FitTab.jsx";

const TABS = [
  ["confirm", "Xác nhận cấu hình"],
  ["fit", "Theo dõi fit"],
  ["diag", "Chẩn đoán"],
];

function notify(title, body) {
  try {
    if (typeof Notification !== "undefined" && Notification.permission === "granted") new Notification(title, { body });
  } catch {
  }
}

function ModelBody({ projectId, project }) {
  const [params, setParams] = useSearchParams();
  const [version, setVersion] = useState(0);
  const [job, setJob] = useState(null);
  const [notifyOn, setNotifyOn] = useState(false);
  const prevStatus = useRef(null);
  const mockMode = params.get("mock");

  const [polling, setPolling] = useState(false);
  const group = useRefreshGroup();
  const fits = useApi((o) => modelApi.fits({ ...o, params: { id: projectId } }), [projectId, version], { isEmpty: () => false, group, background: polling });
  const running = useApi((o) => modelApi.runningJob({ ...o, params: { id: projectId } }), [projectId], { isEmpty: () => false });
  const latest = useApi((o) => modelApi.latestResult({ ...o, params: { id: projectId } }), [projectId, version], { isEmpty: () => false, group, background: polling });
  const system = useApi((o) => settingsApi.getSystem(o), [], { isEmpty: () => false });

  useEffect(() => {
    if (system.data) setNotifyOn(!!system.data.browser_notifications);
  }, [system.data]);

  useEffect(() => {
    if (job) return;
    if (running.data) setJob(running.data);
    else if (running.status === "empty" || (running.status === "ready" && !running.data)) {
      const last = fits.data?.[0];
      if (last) modelApi.job({ params: { id: last.job_id } }).then(setJob).catch(() => {});
    }
  }, [running.status, running.data, fits.data]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!job || isTerminal(job.status)) return undefined;
    return watchJob(job.job_id, setJob);
  }, [job?.job_id, job && isTerminal(job.status)]); // eslint-disable-line react-hooks/exhaustive-deps

  const jobRunning = !!job && !isTerminal(job.status);
  useEffect(() => {
    if (!jobRunning) return undefined;
    const t = setInterval(() => {
      setPolling(true);
      setVersion((v) => v + 1);
    }, 3000);
    return () => {
      clearInterval(t);
      setPolling(false);
    };
  }, [jobRunning]);

  useEffect(() => {
    if (!job) return;
    const was = prevStatus.current;
    prevStatus.current = job.status;
    if (was && !isTerminal(was) && isTerminal(job.status)) {
      setVersion((v) => v + 1);
      if (notifyOn) {
        const text = { succeeded: "Fit đã xong", failed: "Fit bị lỗi", stopped: "Fit đã dừng" }[job.status];
        notify(`Lần fit #${job.number}`, text);
      }
      if (job.status === "succeeded") setParams({ tab: "diag" }, { replace: true });
    }
  }, [job?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const isRunning = !!job && !isTerminal(job.status);
  const defaultTab = isRunning ? "fit" : latest.data ? "diag" : "confirm";
  const tab = TABS.some(([id]) => id === params.get("tab")) ? params.get("tab") : defaultTab;
  const go = (id) => setParams(mockMode ? { tab: id, mock: mockMode } : { tab: id }, { replace: true });

  function onNotify(checked) {
    setNotifyOn(checked);
    if (checked && typeof Notification !== "undefined" && Notification.permission === "default") Notification.requestPermission();
  }

  async function cancel() {
    setJob(await modelApi.cancel({ params: { id: job.job_id } }));
    emit("worker");
    emit("project");
  }

  return (
    <>
      <PageHeader title="Huấn luyện mô hình" />
      <TabBar label="Giai đoạn huấn luyện" tabs={TABS} value={tab} onChange={go} badge={(id) => (id === "fit" && isRunning ? <span className="ml-1.5 inline-flex align-[-2px]" role="img" aria-label="đang chạy">{icons.spinner}</span> : null)} />

      {tab === "confirm" && (
        <ConfirmTab
          projectId={projectId}
          running={isRunning}
          mockMode={mockMode}
          onStarted={(r) => {
            prevStatus.current = null;
            setJob({ job_id: r.job_id, fit_id: r.fit_id, number: (fits.data?.[0]?.number ?? 0) + 1, status: "queued", progress: 0, stages: [], elapsed_s: 0, started_at: new Date().toISOString() });
            setVersion((v) => v + 1);
            go("fit");
          }}
        />
      )}
      {tab === "fit" && <FitTab projectId={projectId} job={job} fits={fits} onCancel={cancel} notify={notifyOn} onNotify={onNotify} />}
      {tab === "diag" && (
        <AsyncView query={latest} errorTitle="Không tải được kết quả mới nhất">
          {(l) => <DiagTab projectId={projectId} fitId={l?.fit_id} version={version} onAcknowledged={() => setVersion((v) => v + 1)} />}
        </AsyncView>
      )}
    </>
  );
}

export default function ModelPage() {
  const { projectId } = useParams();
  const project = useProject(projectId);
  const dataset = useApi((o) => datasetsApi.forProject({ ...o, params: { id: projectId } }), [projectId], { isEmpty: () => false });

  return (
    <AppShell
      mode="project"
      notFound={isProjectMissing(project)}
      active="modeling"
      status={project.data?.status ?? "none"}
      crumbs={[{ label: "Dự án", to: "/projects" }, { label: project.data?.name ?? `#${projectId}` }, { label: "Huấn luyện mô hình" }]}
    >
      <AsyncView query={dataset} errorTitle="Không tải được tập dữ liệu">
        {(d) =>
          d?.mapping.saved_at ? (
            <ModelBody projectId={projectId} project={project.data} />
          ) : (
            <section className="card flex flex-col items-center gap-3 px-6 py-10 text-center">
              <h2 className="m-0 text-section-title">Chưa có dữ liệu để huấn luyện</h2>
              <p className="m-0 max-w-[420px] text-body text-ink-secondary">Hãy chọn tệp và lưu ánh xạ cột ở Bước 1, rồi hoàn tất Bước 2 và 3.</p>
              <Link to={`/projects/${projectId}/upload`} className="btn btn-primary">Về Bước 1</Link>
            </section>
          )
        }
      </AsyncView>
    </AppShell>
  );
}
