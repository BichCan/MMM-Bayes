import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import AppShell, { PageHeader } from "../components/layout/AppShell.jsx";
import { AsyncView, EmptyState, TableSkeleton } from "../components/ui/AsyncState.jsx";
import { ACTIVITY_TYPES, activityApi, activityToCsv } from "../api/activity.js";
import { projectsApi } from "../api/projects.js";
import { useApi } from "../hooks/useApi.js";
import { dayLabel, formatTime } from "../lib/format.js";

const RESULT = {
  saved: { text: "Đã lưu", cls: "text-good-text" },
  running: { text: "Đang chạy", cls: "text-brand" },
  error: { text: "Lỗi", cls: "text-critical-text" },
};

function groupByDay(rows) {
  const groups = [];
  for (const a of rows) {
    const label = dayLabel(a.at);
    const last = groups[groups.length - 1];
    if (last?.label === label) last.rows.push(a);
    else groups.push({ label, rows: [a] });
  }
  return groups;
}

function downloadCsv(rows) {
  const url = URL.createObjectURL(new Blob([activityToCsv(rows)], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "nhat-ky-hoat-dong.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export default function ActivityPage() {
  const [filters, setFilters] = useState({ type: "", project: "", days: "7" });
  const list = useApi((o) => activityApi.list({ ...o, query: filters }), [filters.type, filters.project, filters.days], { isEmpty: (d) => d.length === 0 });
  const projects = useApi((o) => projectsApi.list(o), []);
  const set = (key) => (e) => setFilters((f) => ({ ...f, [key]: e.target.value }));

  return (
    <AppShell crumbs={[{ label: "Hoạt động" }]}>
      <PageHeader title="Hoạt động" description="Mọi quyết định của bạn được ghi lại, dùng làm bằng chứng cho báo cáo khóa luận." />

      <section className="card flex flex-col p-0">
        <div className="flex flex-wrap items-end gap-3 px-6 pb-4 pt-5">
          <div className="flex flex-[1_1_200px] flex-col gap-1">
            <label htmlFor="at" className="text-label">Loại thao tác</label>
            <select id="at" className="field" value={filters.type} onChange={set("type")}>
              <option value="">Tất cả</option>
              {Object.entries(ACTIVITY_TYPES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </div>
          <div className="flex flex-[1_1_200px] flex-col gap-1">
            <label htmlFor="ap" className="text-label">Dự án</label>
            <select id="ap" className="field" value={filters.project} onChange={set("project")}>
              <option value="">Tất cả dự án</option>
              {projects.data?.items.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="flex flex-[1_1_200px] flex-col gap-1">
            <label htmlFor="ad" className="text-label">Khoảng thời gian</label>
            <select id="ad" className="field" value={filters.days} onChange={set("days")}>
              <option value="7">7 ngày qua</option>
              <option value="30">30 ngày qua</option>
              <option value="">Tất cả</option>
            </select>
          </div>
          <button type="button" className="btn btn-secondary" disabled={!list.data?.length} onClick={() => downloadCsv(list.data)}>
            Xuất nhật ký CSV
          </button>
        </div>

        <div className="pb-5">
          <AsyncView loading={<TableSkeleton rows={6} />} query={list} empty={<EmptyState title="Không có hoạt động nào" description="Thử mở rộng khoảng thời gian hoặc bỏ bớt bộ lọc." />}>
            {(rows) => (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[860px] border-collapse">
                  <thead>
                    <tr>
                      <th className="th w-20 pl-6">Giờ</th>
                      <th className="th w-[120px]">Loại</th>
                      <th className="th">Thao tác</th>
                      <th className="th w-[180px]">Dự án</th>
                      <th className="th w-40 pr-6">Kết quả</th>
                    </tr>
                  </thead>
                  <tbody>
                    {groupByDay(rows).map((g) => (
                      <Fragment key={g.label}>
                        <tr>
                          <td colSpan={5} className="border-t border-line bg-surface-page px-6 py-2 text-caption font-semibold text-ink-secondary">{g.label}</td>
                        </tr>
                        {g.rows.map((a) => {
                          const r = RESULT[a.result] ?? RESULT.saved;
                          return (
                            <tr key={a.id}>
                              <td className="td pl-6 font-mono">{formatTime(a.at)}</td>
                              <td className="td"><span className="tag">{ACTIVITY_TYPES[a.type] ?? a.type}</span></td>
                              <td className="td">
                                {a.action}
                                {a.detail && <div className={`text-caption ${a.result === "error" ? "text-critical-text" : "text-ink-muted"}`}>{a.detail}</div>}
                              </td>
                              <td className="td text-ink-secondary">{a.project_name ?? "—"}</td>
                              <td className={`td pr-6 text-data ${r.cls}`}>
                                {r.text}
                                {a.result === "error" && a.project_id != null && <>, <Link to={`/projects/${a.project_id}/model`}>xem</Link></>}
                              </td>
                            </tr>
                          );
                        })}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </AsyncView>
        </div>
      </section>
    </AppShell>
  );
}
