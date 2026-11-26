import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AppShell, { PageHeader } from "../../components/layout/AppShell.jsx";
import { AsyncView, EmptyState } from "../../components/ui/AsyncState.jsx";
import { datasetsApi } from "../../api/datasets.js";
import { featuresApi } from "../../api/features.js";
import { useApi, useRefreshGroup } from "../../hooks/useApi.js";
import { isProjectMissing, useProject } from "../../hooks/useProject.js";
import CalendarSection from "./CalendarSection.jsx";
import SpikesSection from "./SpikesSection.jsx";
import TransformsSection from "./TransformsSection.jsx";

function FeaturesBody({ projectId, dataset }) {
  const navigate = useNavigate();
  const [version, setVersion] = useState(0);
  const [error, setError] = useState("");
  const [going, setGoing] = useState(false);
  const bump = () => setVersion((v) => v + 1);
  const params = { id: projectId };

  const group = useRefreshGroup();
  const anomalies = useApi((o) => featuresApi.anomalies({ ...o, params }), [projectId, version], { isEmpty: () => false, group });
  const events = useApi((o) => featuresApi.events.list({ ...o, params }), [projectId, version], { isEmpty: () => false, group });
  const transforms = useApi((o) => featuresApi.transforms.get({ ...o, params }), [projectId, version, dataset.id, dataset.groups.map((g) => `${g.id}${g.status}`).join()], { isEmpty: () => false, group });

  const [prefill, setPrefill] = useState(null);
  const [unsaved, setUnsaved] = useState(false);
  const blocked = unsaved;

  useEffect(() => {
    if (!unsaved) return undefined;
    const warn = (ev) => { ev.preventDefault(); ev.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  async function next() {
    setGoing(true);
    setError("");
    try {
      await featuresApi.complete({ params });
      navigate(`/projects/${projectId}/model`);
    } catch (err) {
      setError(err.message);
      setGoing(false);
    }
  }

  return (
    <>
      <nav aria-label="Phần trong trang" className="flex flex-wrap gap-2">
        {[["spikes", "1. Biến động doanh thu"], ["events", "2. Sự kiện"], ["transforms", "3. Adstock, bão hòa & prior"]].map(([id, label]) => (
          <a key={id} href={`#${id}`} className="rounded-md border border-line bg-surface-card px-3 py-1.5 text-label text-ink no-underline hover:bg-surface-sunken">{label}</a>
        ))}
      </nav>
      <SpikesSection projectId={projectId} query={anomalies} events={events.data} onChanged={bump} onPickSpike={(date) => setPrefill({ date, nonce: Date.now() })} />
      <CalendarSection projectId={projectId} query={events} onChanged={bump} prefill={prefill} onPrefillDone={() => setPrefill(null)} />
      <TransformsSection projectId={projectId} query={transforms} onChanged={bump} dataset={dataset} onDirtyChange={setUnsaved} />

      {error && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{error}</p>}
      <footer className="flex flex-wrap items-center justify-between gap-3">
        <span className={`text-label ${blocked ? "text-warning-text" : "text-good-text"}`}>
          {unsaved ? "Có thay đổi adstock, bão hòa hoặc prior chưa lưu. Bấm “Lưu cấu hình” ở mục 3 trước khi tiếp tục." : "Đổi chế độ doanh thu chỉ là cảnh báo, không chặn fit"}
        </span>
        <div className="flex gap-3">
          <Link to={`/projects/${projectId}/quality`} className="btn btn-secondary">← Chất lượng dữ liệu</Link>
          <button type="button" className="btn btn-primary" disabled={blocked || going} onClick={next}>{going ? "Đang chuyển…" : "Tiếp tục: Huấn luyện mô hình"}</button>
        </div>
      </footer>
    </>
  );
}

export default function FeaturesPage() {
  const { projectId } = useParams();
  const project = useProject(projectId);
  const dataset = useApi((o) => datasetsApi.forProject({ ...o, params: { id: projectId } }), [projectId], { isEmpty: () => false });
  const company = project.data?.company;

  return (
    <AppShell
      mode="project"
      notFound={isProjectMissing(project)}
      active="features"
      status={project.data?.status ?? "none"}
      crumbs={[{ label: "Dự án", to: "/projects" }, { label: project.data?.name ?? `#${projectId}` }, { label: "Tạo đặc trưng" }]}
    >
      <PageHeader eyebrow={company ? `${company.name}, ${company.industry} › ${company.subindustry}` : undefined} title="Tạo đặc trưng" />
      <AsyncView query={dataset} errorTitle="Không tải được tập dữ liệu">
        {(d) =>
          d?.mapping.saved_at ? (
            <FeaturesBody projectId={projectId} dataset={d} />
          ) : (
            <section className="card">
              <EmptyState
                title="Chưa có ánh xạ cột"
                description="Hãy chọn tệp, lưu ánh xạ cột và kiểm tra chất lượng dữ liệu trước khi tạo đặc trưng."
                action={<Link to={`/projects/${projectId}/upload`} className="btn btn-primary">Về Bước 1</Link>}
              />
            </section>
          )
        }
      </AsyncView>
    </AppShell>
  );
}
