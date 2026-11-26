import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AppShell, { PageHeader } from "../../components/layout/AppShell.jsx";
import { AsyncView } from "../../components/ui/AsyncState.jsx";
import { modelApi } from "../../api/model.js";
import { reportApi } from "../../api/report.js";
import { useApi } from "../../hooks/useApi.js";
import { isProjectMissing, useProject } from "../../hooks/useProject.js";
import { saveBlob } from "../../lib/download.js";
import ResultsTab from "./ResultsTab.jsx";

function periodOptions(meta) {
  const first = Number(meta.date_from?.slice(0, 4));
  const last = Number(meta.date_to?.slice(0, 4));
  const years = first && last && last > first ? Array.from({ length: last - first + 1 }, (_, i) => last - i) : [];
  return [["all", "Toàn bộ dữ liệu"], ...years.map((y) => [`y${y}`, `Năm ${y}`])];
}

function Locked({ projectId, title, text, to, action }) {
  return (
    <section className="card flex flex-col items-center gap-3 px-6 py-10 text-center">
      <h2 className="m-0 text-section-title">{title}</h2>
      <p className="m-0 max-w-[460px] text-body text-ink-secondary">{text}</p>
      <Link to={to} className="btn btn-primary">{action}</Link>
    </section>
  );
}

function ReportBody({ projectId, latest }) {
  const navigate = useNavigate();
  const [period, setPeriod] = useState("all");
  const [note, setNote] = useState("");
  const [going, setGoing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [goError, setGoError] = useState("");
  const fitId = latest.fit_id;
  const meta = useApi((o) => reportApi.meta({ ...o, params: { id: fitId } }), [fitId], { isEmpty: () => false });

  async function goOptimize() {
    setGoing(true);
    setGoError("");
    try {
      await reportApi.complete({ params: { id: projectId } });
      navigate(`/projects/${projectId}/optimize`);
    } catch (err) {
      setGoError(err.message);
      setGoing(false);
    }
  }

  async function exportReport() {
    setNote("");
    setExporting(true);
    try {
      const { blob, filename } = await reportApi.exportReport({ params: { id: fitId }, query: { period } });
      saveBlob(blob, filename ?? `bao-cao-fit-${fitId}.pdf`);
      setNote("Đã tạo báo cáo PDF và tải về máy.");
    } catch (err) {
      setNote(`Không xuất được báo cáo: ${err.message}`);
    } finally {
      setExporting(false);
    }
  }

  return (
    <AsyncView query={meta} errorTitle="Không tải được báo cáo">
      {(m) => (
        <>
          <PageHeader
            eyebrow={`${m.industry ?? "—"} › ${m.subindustry ?? "—"}, lần fit #${m.number}, ${m.reliable ? "chẩn đoán đạt" : "chẩn đoán chưa đạt"}`}
            title={`Kết quả, ${m.company ?? m.project_name}`}
            actions={
              <>
                <div className="flex items-center gap-2">
                  <label htmlFor="period" className="text-caption text-ink-secondary">Giai đoạn</label>
                  <select id="period" className="field w-auto" value={period} onChange={(e) => setPeriod(e.target.value)}>
                    {periodOptions(m).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                  </select>
                </div>
                <button type="button" className="btn btn-secondary" disabled={exporting} onClick={exportReport}>{exporting ? "Đang tạo PDF…" : "Xuất báo cáo PDF"}</button>
              </>
            }
          />
          {note && <p role="status" className="m-0 text-data text-ink-secondary">{note}</p>}
          {!m.reliable && (
            <p role="note" className="m-0 rounded-md border border-warning-text bg-warning-bg p-3 text-data">
              <strong className="font-semibold">Kết quả chưa đáng tin.</strong> Chẩn đoán của lần fit #{m.number} không đạt một số ngưỡng và bạn đã chọn vẫn xem. Mọi khối bên dưới đều gắn nhãn “chưa đáng tin”; đừng dùng để ra quyết định nếu chưa chạy lại.
            </p>
          )}
          <ResultsTab fitId={fitId} period={period} meta={m} />
          <nav aria-label="Chuyển bước" className="flex flex-wrap justify-between gap-3 border-t border-line pt-4">
            <Link to={`/projects/${projectId}/model?tab=diag`} className="btn btn-secondary">← Chẩn đoán lần fit</Link>
            <div className="flex flex-col items-end gap-1">
              <button type="button" className="btn btn-primary" disabled={going} onClick={goOptimize}>{going ? "Đang chuyển…" : "Tiếp tục: Tối ưu ngân sách"}</button>
              {goError && <span role="alert" className="text-caption text-critical-text">{goError}</span>}
            </div>
          </nav>
        </>
      )}
    </AsyncView>
  );
}

export default function ReportPage() {
  const { projectId } = useParams();
  const project = useProject(projectId);
  const latest = useApi((o) => modelApi.latestResult({ ...o, params: { id: projectId } }), [projectId], { isEmpty: () => false });
  const modelUrl = `/projects/${projectId}/model`;

  return (
    <AppShell
      mode="project"
      notFound={isProjectMissing(project)}
      active="reporting"
      status={project.data?.status ?? "none"}
      crumbs={[{ label: "Dự án", to: "/projects" }, { label: project.data?.name ?? `#${projectId}` }, { label: "Báo cáo" }]}
    >
      <AsyncView query={latest} errorTitle="Không tải được kết quả fit">
        {(l) =>
          !l ? (
            <>
              <PageHeader title="Báo cáo" />
              <Locked projectId={projectId} title="Chưa có kết quả để báo cáo" text="Hãy xác nhận cấu hình và chạy fit ở Bước 4. Báo cáo mở ra khi một lần fit hoàn tất." to={modelUrl} action="Về Bước 4, Huấn luyện mô hình" />
            </>
          ) : !l.passed && !l.acknowledged_unreliable ? (
            <>
              <PageHeader title="Báo cáo" />
              <Locked projectId={projectId} title="Kết quả đang bị khóa" text={`Lần fit #${l.number} không đạt ngưỡng chẩn đoán. Bạn có thể chỉnh cấu hình và fit lại, hoặc chọn vẫn xem kết quả kèm nhãn “chưa đáng tin” ở tab Chẩn đoán.`} to={`${modelUrl}?tab=diag`} action="Mở tab Chẩn đoán" />
            </>
          ) : (
            <ReportBody projectId={projectId} latest={l} />
          )
        }
      </AsyncView>
    </AppShell>
  );
}
