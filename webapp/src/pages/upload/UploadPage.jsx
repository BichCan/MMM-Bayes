import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import AppShell, { PageHeader } from "../../components/layout/AppShell.jsx";
import CompanyProfile from "../../components/layout/CompanyProfile.jsx";
import { AsyncView, EmptyState } from "../../components/ui/AsyncState.jsx";
import { datasetsApi } from "../../api/datasets.js";
import { qualityApi } from "../../api/quality.js";
import { useApi } from "../../hooks/useApi.js";
import { isProjectMissing, useProject } from "../../hooks/useProject.js";
import ChannelGroups from "./ChannelGroups.jsx";
import MappingTable, { mappingProblems } from "./MappingTable.jsx";
import SourceCard from "./SourceCard.jsx";

const toDraft = (m) => ({ date: m.date, revenue: m.revenue, discount: m.discount ?? null, channels: m.channels.map((c) => ({ ...c })) });

function SidePanels({ draft, dataset }) {
  const used = new Set([draft.date, draft.revenue, draft.discount, ...draft.channels.map((c) => c.column)]);
  const unmapped = dataset.columns.filter((c) => !used.has(c.name));
  const bad = new Set(mappingProblems(draft, dataset.columns).map((p) => p.id));
  const channelCount = draft.channels.filter((c) => c.column && !bad.has(`col-${c.id}`)).length;
  const revenueOk = !!draft.revenue && !bad.has("map-revenue");
  return (
    <div className="flex min-w-0 flex-[1_1_260px] flex-col gap-4">
      <section className="card flex flex-col gap-2.5 p-5">
        <h2 className="m-0 text-section-title">Cột không dùng ({unmapped.length})</h2>
        {unmapped.length ? (
          <div className="flex flex-wrap gap-1.5">{unmapped.map((c) => <span key={c.name} className="tag font-mono">{c.name}</span>)}</div>
        ) : (
          <span className="text-caption text-ink-muted">Mọi cột trong tệp đều đã được gán.</span>
        )}
        <span className="text-caption text-ink-muted">Bị bỏ qua khi fit. Thông tin ngành lấy từ hồ sơ doanh nghiệp, không lấy từ tệp.</span>
      </section>
      <section className="card flex flex-col gap-2.5 p-5">
        <h2 className="m-0 text-section-title">Thành phần khả dụng</h2>
        <div className="flex justify-between gap-3 text-body">
          <span>Doanh thu mục tiêu</span>
          <span className={revenueOk ? "text-label text-good-text" : "text-label text-critical-text"}>{revenueOk ? "Bật" : "Tắt"}</span>
        </div>
        <div className="flex flex-col gap-0.5 text-body">
          <div className="flex justify-between gap-3">
            <span>Giảm giá (biến kiểm soát)</span>
            <span className={draft.discount ? "text-label text-good-text" : "text-label text-warning-text"}>{draft.discount ? "Bật" : "— Không có"}</span>
          </div>
          {!draft.discount && <span className="text-caption text-ink-muted">Không có cột giảm giá: mô hình không tách được tác động khuyến mãi. Bạn có thể gắn nhãn ngày khuyến mãi ở bước Tạo đặc trưng.</span>}
        </div>
        <div className="flex justify-between gap-3 text-body">
          <span>{channelCount} kênh chi tiêu</span>
          <span className={channelCount ? "text-label text-good-text" : "text-label text-critical-text"}>{channelCount ? "Bật" : "Tắt"}</span>
        </div>
      </section>
    </div>
  );
}

function MappingEditor({ projectId, dataset, profileSaved, onChanged }) {
  const navigate = useNavigate();
  const [draft, setDraft] = useState(() => toDraft(dataset.mapping));
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  const savedKey = dataset.mapping.saved_at ?? dataset.id;
  useEffect(() => {
    setDraft(toDraft(dataset.mapping));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataset.id, savedKey]);

  const problems = useMemo(() => mappingProblems(draft, dataset.columns), [draft, dataset.columns]);
  const dirty = useMemo(() => JSON.stringify(draft) !== JSON.stringify(toDraft(dataset.mapping)), [draft, dataset.mapping]);
  const neverSaved = !dataset.mapping.saved_at;
  const lowSpend = useMemo(() => new Map((dataset.low_spend_channels ?? []).map((c) => [c.column, c.share])), [dataset.low_spend_channels]);

  async function save(thenCheck) {
    setBusy(thenCheck ? "check" : "save");
    setError("");
    setDone(false);
    try {
      await datasetsApi.putMapping({ params: { id: projectId }, body: draft });
      if (thenCheck) {
        await qualityApi.run({ params: { id: projectId } });
        navigate(`/projects/${projectId}/quality`);
        return;
      }
      setDone(true);
      onChanged();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      {neverSaved && (
        <p role="note" className="m-0 rounded-md border border-warning-text bg-warning-bg p-3 text-data">
          Đây là gợi ý ánh xạ theo tên cột, chưa được lưu. Hãy kiểm tra từng dòng rồi bấm “Lưu ánh xạ”.
        </p>
      )}
      <div className="flex flex-wrap items-start gap-4">
        <MappingTable draft={draft} columns={dataset.columns} lowSpend={lowSpend} onChange={(next) => { setDraft(next); setDone(false); }} />
        <SidePanels draft={draft} dataset={dataset} />
      </div>

      <ChannelGroups dataset={dataset} mappingDirty={dirty || neverSaved} onChanged={onChanged} />

      {problems.length > 0 && (
        <div role="alert" className="flex flex-col gap-1 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">
          <strong className="text-label">Còn {problems.length} dòng ánh xạ chưa hợp lệ. Sửa xong mới lưu được:</strong>
          <ul className="m-0 list-disc pl-5">
            {problems.map((p) => <li key={p.id}><a href={`#${p.id}`} className="text-critical-text" onClick={(ev) => { ev.preventDefault(); document.getElementById(p.id)?.focus(); }}>{p.label}</a>: {p.text.replace("✕ ", "")}</li>)}
          </ul>
        </div>
      )}
      {!profileSaved && (
        <p className="m-0 text-caption text-ink-secondary">
          Hồ sơ doanh nghiệp chưa lưu. <a href="#company-profile" className="text-brand" onClick={(ev) => { ev.preventDefault(); document.getElementById("company-profile")?.scrollIntoView({ block: "start" }); document.getElementById("company-profile")?.querySelector("input,select")?.focus(); }}>Đi tới form hồ sơ</a>
        </p>
      )}
      {error && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{error}</p>}
      <footer className="flex flex-wrap items-center justify-between gap-3">
        {!profileSaved ? (
          <span className="text-label text-warning-text">Lưu hồ sơ doanh nghiệp ở panel trái trước khi tiếp tục</span>
        ) : done ? (
          <span role="status" className="text-label text-good-text">Đã lưu ánh xạ</span>
        ) : (
          <span />
        )}
        <div className="flex flex-wrap gap-3">
          <button type="button" className="btn btn-secondary" disabled={!!busy || (!dirty && !neverSaved) || problems.length > 0} onClick={() => save(false)}>
            {busy === "save" ? "Đang lưu…" : "Lưu ánh xạ"}
          </button>
          <button type="button" className="btn btn-primary" disabled={!!busy || !profileSaved || problems.length > 0} onClick={() => save(true)}>
            {busy === "check" ? "Đang kiểm tra…" : "Lưu & kiểm tra chất lượng"}
          </button>
        </div>
      </footer>
    </>
  );
}

export default function UploadPage() {
  const { projectId } = useParams();
  const [profileSaved, setProfileSaved] = useState(false);
  const project = useProject(projectId);
  const dataset = useApi((o) => datasetsApi.forProject({ ...o, params: { id: projectId } }), [projectId], { isEmpty: () => false });

  return (
    <AppShell
      mode="project"
      notFound={isProjectMissing(project)}
      active="upload"
      status={project.data?.status ?? "none"}
      crumbs={[{ label: "Dự án", to: "/projects" }, { label: project.data?.name ?? `#${projectId}` }, { label: "Tải dữ liệu & ánh xạ" }]}
      aside={<CompanyProfile projectId={projectId} onSaved={() => setProfileSaved(true)} />}
    >
      <PageHeader
        title="Tải dữ liệu & ánh xạ cột"
        description="Chỉ ánh xạ các cột cần cho fit: ngày, doanh thu, chi tiêu theo kênh. Vai trò không có cột thì thành phần tương ứng bị tắt; hệ thống không điền giá trị thay thế."
      />
      <SourceCard projectId={projectId} dataset={dataset.data} onChanged={dataset.reload} />
      <AsyncView query={dataset} errorTitle="Không tải được tập dữ liệu">
        {(d) =>
          d ? (
            <MappingEditor projectId={projectId} dataset={d} profileSaved={profileSaved} onChanged={dataset.reload} />
          ) : (
            <section className="card">
              <EmptyState title="Chưa chọn tệp dữ liệu" description="Chọn một tệp CSV có sẵn hoặc tải tệp mới ở khung phía trên để bắt đầu ánh xạ cột." />
            </section>
          )
        }
      </AsyncView>
    </AppShell>
  );
}
