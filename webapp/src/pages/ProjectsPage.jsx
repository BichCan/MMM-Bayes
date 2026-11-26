import { useCallback, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import AppShell, { PageHeader } from "../components/layout/AppShell.jsx";
import { icons } from "../components/layout/Icons.jsx";
import { PROJECT_STATUS, PROJECT_STEPS, projectStepUrl } from "../components/layout/routes.js";
import { AsyncView, EmptyState, TableSkeleton } from "../components/ui/AsyncState.jsx";
import ConfirmDialog from "../components/ui/ConfirmDialog.jsx";
import StatusPill from "../components/ui/StatusPill.jsx";
import RenameProjectDialog from "../components/projects/RenameProjectDialog.jsx";
import { projectsApi } from "../api/projects.js";
import { useApi } from "../hooks/useApi.js";
import { relativeTime } from "../lib/format.js";

function CreateProject() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", description: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    if (!form.name.trim()) return setError("Hãy nhập tên dự án.");
    setBusy(true);
    setError("");
    try {
      const project = await projectsApi.create({ body: form });
      navigate(`/projects/${project.id}/upload`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <form className="card flex flex-wrap items-end gap-3" onSubmit={submit} noValidate>
      <div className="flex flex-[2_1_260px] flex-col gap-1">
        <label htmlFor="project-name" className="text-label">Tên dự án mới</label>
        <input id="project-name" className="field" placeholder="VD: Retail MMM 2026" value={form.name} aria-invalid={!!error || undefined} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
      </div>
      <div className="flex flex-[3_1_320px] flex-col gap-1">
        <label htmlFor="project-desc" className="text-label">Mô tả (không bắt buộc)</label>
        <input id="project-desc" className="field" placeholder="Phạm vi dữ liệu, mục tiêu" value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} />
      </div>
      <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Đang tạo…" : "Tạo dự án"}</button>
      {error && <p role="alert" className="m-0 basis-full text-data text-critical-text">{error}</p>}
    </form>
  );
}

function StepProgress({ project }) {
  const total = PROJECT_STEPS.length;
  const step = PROJECT_STEPS.find((s) => s.id === project.current_step);
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-data">Bước {project.step_index}/{total}: {step?.vi}</span>
      <span className="block h-1.5 w-[140px] rounded-sm bg-surface-sunken">
        <span className="block h-1.5 rounded-sm bg-brand" style={{ width: `${((project.step_index - 1) / (total - 1)) * 100}%` }} />
      </span>
    </div>
  );
}

export default function ProjectsPage() {
  const [filters, setFilters] = useState({ q: "", status: "", step: "" });
  const list = useApi((o) => projectsApi.list({ ...o, query: filters }), [filters.q, filters.status, filters.step], { isEmpty: (d) => d.total === 0 });
  const [toDelete, setToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [toRename, setToRename] = useState(null);

  const setFilter = (key) => (e) => setFilters((f) => ({ ...f, [key]: e.target.value }));
  const filtered = filters.q || filters.status || filters.step;

  const closeRename = useCallback(() => setToRename(null), []);

  async function confirmDelete() {
    setDeleting(true);
    setDeleteError("");
    try {
      await projectsApi.remove({ params: { id: toDelete.id } });
      setToDelete(null);
      list.reload();
    } catch (err) {
      setDeleteError(err.message);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <AppShell crumbs={[{ label: "Dự án" }]}>
      <PageHeader title="Dự án" description="Mỗi dự án là dữ liệu của một doanh nghiệp, kèm hồ sơ ngành và các lần fit riêng." />
      <CreateProject />

      <section className="card flex flex-col p-0">
        <div className="flex flex-wrap items-end gap-3 px-6 pb-4 pt-5">
          <div className="flex flex-[2_1_240px] flex-col gap-1">
            <label htmlFor="q" className="text-label">Tìm</label>
            <input id="q" type="search" className="field" placeholder="Tên dự án…" value={filters.q} onChange={setFilter("q")} />
          </div>
          <div className="flex flex-[1_1_180px] flex-col gap-1">
            <label htmlFor="status" className="text-label">Trạng thái</label>
            <select id="status" className="field" value={filters.status} onChange={setFilter("status")}>
              <option value="">Tất cả</option>
              {Object.entries(PROJECT_STATUS).map(([id, s]) => <option key={id} value={id}>{s.short}</option>)}
            </select>
          </div>
          <div className="flex flex-[1_1_180px] flex-col gap-1">
            <label htmlFor="step" className="text-label">Bước</label>
            <select id="step" className="field" value={filters.step} onChange={setFilter("step")}>
              <option value="">Mọi bước</option>
              {PROJECT_STEPS.map((s, i) => <option key={s.id} value={s.id}>{i + 1}. {s.vi}</option>)}
            </select>
          </div>
          <span className="pb-3 text-caption text-ink-muted">{list.data ? `${list.data.total} dự án` : ""}</span>
        </div>

        <div className="px-0 pb-5">
          <AsyncView loading={<TableSkeleton rows={6} />}
            query={list}
            empty={
              <EmptyState
                title={filtered ? "Không có dự án khớp bộ lọc" : "Chưa có dự án nào"}
                description={filtered ? "Thử bỏ bớt bộ lọc hoặc đổi từ khóa tìm." : "Nhập tên ở khung phía trên để tạo dự án đầu tiên."}
              />
            }
          >
            {(data) => (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[900px] border-collapse">
                  <thead>
                    <tr>
                      <th className="th pl-6">Tên dự án</th>
                      <th className="th">Doanh nghiệp</th>
                      <th className="th">Ngành › Ngành phụ</th>
                      <th className="th">Bước hiện tại</th>
                      <th className="th">Trạng thái</th>
                      <th className="th">Cập nhật</th>
                      <th className="th pr-6 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((p) => (
                      <tr key={p.id}>
                        <td className="td pl-6">
                          <Link to={projectStepUrl(p)} className="font-semibold [overflow-wrap:anywhere]">{p.name}</Link>
                          <div className="text-caption text-ink-muted">{p.description || "chưa có mô tả"}</div>
                        </td>
                        <td className={`td [overflow-wrap:anywhere] ${p.company ? "" : "text-ink-muted"}`}>{p.company?.name ?? "Chưa điền hồ sơ"}</td>
                        <td className={`td ${p.company ? "text-ink-secondary" : "text-ink-muted"}`}>
                          {p.company ? `${p.company.industry} › ${p.company.subindustry}` : "—"}
                        </td>
                        <td className="td"><StepProgress project={p} /></td>
                        <td className="td"><StatusPill status={p.status} /></td>
                        <td className="td text-caption text-ink-muted">{relativeTime(p.updated_at)}</td>
                        <td className="td whitespace-nowrap pr-6 text-right">
                          <Link to={projectStepUrl(p)} className="btn btn-secondary btn-sm">Mở</Link>{" "}
                          <button type="button" className="btn-icon" aria-label={`Đổi tên dự án ${p.name}`} title="Đổi tên" onClick={() => setToRename(p)}>
                            {icons.pencil}
                          </button>
                          <button type="button" className="btn-icon" aria-label={`Xóa dự án ${p.name}`} onClick={() => { setDeleteError(""); setToDelete(p); }}>
                            {icons.trash}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </AsyncView>
        </div>
      </section>

      <RenameProjectDialog project={toRename} onClose={closeRename} onSaved={list.reload} />

      <ConfirmDialog
        open={!!toDelete}
        title="Xóa dự án?"
        busy={deleting}
        error={deleteError}
        confirmLabel="Xóa dự án"
        onConfirm={confirmDelete}
        onCancel={() => setToDelete(null)}
      >
        Dự án <strong className="font-semibold text-ink">{toDelete?.name}</strong> và các lần fit của nó sẽ bị xóa. Tệp CSV gốc vẫn được giữ lại trong mục Tệp dữ liệu.
      </ConfirmDialog>
    </AppShell>
  );
}
