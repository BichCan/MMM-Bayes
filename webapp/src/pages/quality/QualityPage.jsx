import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AppShell, { PageHeader } from "../../components/layout/AppShell.jsx";
import { AsyncView, EmptyState } from "../../components/ui/AsyncState.jsx";
import { datasetsApi } from "../../api/datasets.js";
import { qualityApi } from "../../api/quality.js";
import { useApi, useRefreshGroup } from "../../hooks/useApi.js";
import { isProjectMissing, useProject } from "../../hooks/useProject.js";
import DataEditor from "./DataEditor.jsx";
import { HistorySection, MissingSection, OutliersSection, ReliabilitySection, StructuralSection } from "./QualitySections.jsx";

function QualityBody({ projectId }) {
  const navigate = useNavigate();
  const [version, setVersion] = useState(0);
  const [editor, setEditor] = useState(null);
  const [params, setParams] = useState({ method: "iqr", k: 3 });
  const [error, setError] = useState("");
  const [going, setGoing] = useState(false);
  const [completeWarnings, setCompleteWarnings] = useState([]);
  const bump = () => {
    setCompleteWarnings([]);
    setVersion((v) => v + 1);
  };
  const goFeatures = () => navigate(`/projects/${projectId}/features`);
  const id = { id: projectId };
  const group = useRefreshGroup();

  const structural = useApi((o) => qualityApi.structural({ ...o, params: id }), [projectId, version], { group });
  const reliability = useApi((o) => qualityApi.reliability({ ...o, params: id }), [projectId, version], { isEmpty: () => false, group });
  const missing = useApi((o) => qualityApi.missing({ ...o, params: id }), [projectId, version], { group });
  const outliers = useApi((o) => qualityApi.outliers({ ...o, params: id, query: params }), [projectId, version, params.method, params.k], { group });
  const actions = useApi((o) => qualityApi.actions({ ...o, params: id }), [projectId, version], { group });

  const errors = structural.data?.length ?? 0;
  const warnings = (reliability.data ?? []).filter((c) => c.status === "warn").length;
  const structuralBlocked = structural.status !== "empty" && (structural.status !== "ready" || errors > 0);
  const gaps = missing.data ?? [];
  const missingBlocked = missing.status !== "empty" && (missing.status !== "ready" || gaps.length > 0);
  const blocked = structuralBlocked || missingBlocked;
  const gapCells = gaps.reduce((a, r) => a + r.count, 0);
  const blockReason = structuralBlocked
    ? `Còn ${errors || "một số"} lỗi cấu trúc, nút tiếp tục bị khóa`
    : missing.status === "ready"
      ? `Còn ${gapCells} ô trống hoặc ngày thiếu ở ${gaps.length} mục. Điền xong hoặc xóa dòng mới được tiếp tục. Dùng nút xử lý nhanh hoặc “Sửa trong bảng dữ liệu” để tự điền từng ô${gaps.some((r) => r.kind === "dates") ? " (ngày thiếu: bấm “Thêm ngày bị thiếu” trước, rồi điền các ô trống)" : ""}`
      : "Đang kiểm tra dữ liệu…";

  async function next() {
    setGoing(true);
    setError("");
    try {
      const res = await qualityApi.complete({ params: id });
      const warns = Array.isArray(res?.warnings) ? res.warnings.filter(Boolean) : [];
      if (warns.length) {
        setCompleteWarnings(warns);
        setGoing(false);
        return;
      }
      goFeatures();
    } catch (err) {
      setError(err.message);
      setGoing(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Chất lượng dữ liệu"
        description="Hệ thống phát hiện; bạn chọn cách xử lý. Tệp gốc giữ nguyên; mọi thay đổi được ghi lại và hoàn tác được."
        actions={
          structural.data && reliability.data ? (
            <span className={`text-label ${errors ? "text-critical-text" : warnings ? "text-warning-text" : "text-good-text"}`}>
              {errors ? `${errors} lỗi cấu trúc` : "Không có lỗi cấu trúc"}
              {warnings ? `, ${warnings} cảnh báo` : ""}
            </span>
          ) : null
        }
      />
      <StructuralSection projectId={projectId} query={structural} onChanged={bump} onEdit={(focus) => setEditor({ focus })} />
      <ReliabilitySection query={reliability} onEdit={(focus) => setEditor({ focus })} />
      <MissingSection projectId={projectId} query={missing} onChanged={bump} onEdit={(focus, filter) => setEditor({ focus, filter })} />
      <OutliersSection
        projectId={projectId}
        query={outliers}
        method={params.method}
        k={params.k}
        onParams={(p) => setParams((cur) => ({ ...cur, ...p }))}
        onChanged={bump}
        onEdit={(focus, filter) => setEditor({ focus, filter })}
      />
      <HistorySection projectId={projectId} query={actions} onChanged={bump} />

      {error && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{error}</p>}
      {completeWarnings.length > 0 && (
        <div role="alert" className="flex flex-col gap-3 rounded-md border border-warning-text bg-warning-bg p-3 text-data">
          <strong className="text-label">Dữ liệu còn điểm cần lưu ý trước khi sang bước tiếp theo</strong>
          <ul className="m-0 flex list-disc flex-col gap-1 pl-5">
            {completeWarnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" className="btn btn-secondary" onClick={() => setCompleteWarnings([])}>Ở lại xử lý</button>
            <button type="button" className="btn btn-primary" onClick={goFeatures}>Vẫn tiếp tục</button>
          </div>
        </div>
      )}
      <footer className="flex flex-wrap items-center justify-between gap-3">
        <span className={`text-label ${blocked ? "text-critical-text" : "text-good-text"}`}>
          {blocked ? blockReason : "Không còn lỗi cấu trúc và không còn giá trị thiếu"}
        </span>
        <div className="flex gap-3">
          <Link to={`/projects/${projectId}/upload`} className="btn btn-secondary">← Ánh xạ cột</Link>
          <button type="button" className="btn btn-primary" disabled={blocked || going} onClick={next}>
            {going ? "Đang chuyển…" : "Tiếp tục: Tạo đặc trưng"}
          </button>
        </div>
      </footer>

      {editor && <DataEditor projectId={projectId} focus={editor.focus} initialFilter={editor.filter} onClose={() => setEditor(null)} onSaved={bump} />}
    </>
  );
}

export default function QualityPage() {
  const { projectId } = useParams();
  const project = useProject(projectId);
  const dataset = useApi((o) => datasetsApi.forProject({ ...o, params: { id: projectId } }), [projectId], { isEmpty: () => false });

  return (
    <AppShell
      mode="project"
      notFound={isProjectMissing(project)}
      active="quality"
      status={project.data?.status ?? "none"}
      crumbs={[{ label: "Dự án", to: "/projects" }, { label: project.data?.name ?? `#${projectId}` }, { label: "Chất lượng dữ liệu" }]}
    >
      <AsyncView query={dataset} errorTitle="Không tải được tập dữ liệu">
        {(d) =>
          d?.mapping.saved_at ? (
            <QualityBody projectId={projectId} />
          ) : (
            <section className="card">
              <EmptyState
                title="Chưa có ánh xạ cột"
                description="Hãy chọn tệp và lưu ánh xạ cột ở Bước 1 trước khi kiểm tra chất lượng dữ liệu."
                action={<Link to={`/projects/${projectId}/upload`} className="btn btn-primary">Về Bước 1</Link>}
              />
            </section>
          )
        }
      </AsyncView>
    </AppShell>
  );
}
