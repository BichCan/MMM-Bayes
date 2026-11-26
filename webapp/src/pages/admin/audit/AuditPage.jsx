import { Fragment, useState } from "react";
import { AUDIT_ACTIONS, AUDIT_ENTITIES, adminApi } from "../../../api/admin.js";
import { icons } from "../../../components/layout/Icons.jsx";
import { AsyncView, EmptyState, TableSkeleton } from "../../../components/ui/AsyncState.jsx";
import { useApi } from "../../../hooks/useApi.js";
import { formatDateTime } from "../../../lib/format.js";
import { AdminHeader, FilterSelect, Pagination } from "../ui.jsx";

const PAGE_SIZE = 50;

const show = (v) => (v === undefined ? "" : v === null ? "null" : typeof v === "object" ? JSON.stringify(v) : String(v));

function diffRows(before, after) {
  const isObj = (v) => v && typeof v === "object" && !Array.isArray(v);
  if (!isObj(before) && !isObj(after)) return [{ key: "giá trị", before: show(before), after: show(after), changed: show(before) !== show(after) }];
  const b = isObj(before) ? before : {};
  const a = isObj(after) ? after : {};
  return [...new Set([...Object.keys(b), ...Object.keys(a)])].map((key) => {
    const bt = isObj(before) ? show(b[key]) : "";
    const at = isObj(after) ? show(a[key]) : "";
    return { key, before: bt, after: at, changed: bt !== at };
  });
}

function DiffTable({ before, after }) {
  const rows = diffRows(before, after);
  return (
    <table className="w-full border-collapse rounded-md border border-line bg-surface-page">
      <thead><tr><th className="th">Trường</th><th className="th">Trước</th><th className="th">Sau</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.key} className={r.changed ? "bg-warning-bg" : ""}>
            <td className="td whitespace-nowrap font-mono text-data">{r.key}{r.changed && <span className="sr-only"> (đã đổi)</span>}</td>
            <td className="td font-mono text-data text-ink-secondary [overflow-wrap:anywhere]">{r.before || <span className="text-ink-muted">Không có</span>}</td>
            <td className="td font-mono text-data [overflow-wrap:anywhere]">{r.after || <span className="text-ink-muted">Không có</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function AuditRow({ a, open, onToggle }) {
  const hasDetail = a.before != null || a.after != null;
  return (
    <Fragment>
      <tr>
        <td className="td pl-6 whitespace-nowrap font-mono text-data">{formatDateTime(a.at)}</td>
        <td className="td text-data">{a.user?.email ?? "Không rõ"}</td>
        <td className="td text-label">{AUDIT_ACTIONS[a.action] ?? a.action}</td>
        <td className="td text-data">{AUDIT_ENTITIES[a.entity] ?? a.entity}{a.entity_id != null && <span className="font-mono text-ink-secondary"> #{a.entity_id}</span>}</td>
        <td className="td pr-6 text-right">
          {hasDetail && (
            <button type="button" className="btn btn-secondary btn-sm" aria-expanded={open} onClick={onToggle}>
              {open ? icons.chevronDown : icons.chevronRight}
              {open ? "Ẩn thay đổi" : "Xem thay đổi"}
            </button>
          )}
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={5} className="td bg-surface-card px-6"><DiffTable before={a.before} after={a.after} /></td>
        </tr>
      )}
    </Fragment>
  );
}

export default function AuditPage() {
  const [entity, setEntity] = useState("");
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState(() => new Set());
  const list = useApi(
    (o) => adminApi.audit({ ...o, query: { entity, page, page_size: PAGE_SIZE } }),
    [entity, page],
    { isEmpty: (d) => d.items.length === 0 },
  );
  const toggle = (id) => setExpanded((s) => {
    const next = new Set(s);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  });

  return (
    <>
      <AdminHeader title="Nhật ký" description="Mọi thay đổi ở khu quản trị: ai sửa, lúc nào, giá trị trước và sau." />
      <section className="card flex flex-col p-0 pb-5">
        <div className="flex flex-wrap items-end gap-3 px-6 pb-4 pt-5">
          <div className="max-w-[280px] flex-1">
            <FilterSelect label="Loại đối tượng" value={entity} options={AUDIT_ENTITIES} onChange={(v) => { setEntity(v); setPage(1); }} />
          </div>
        </div>
        <AsyncView query={list} loading={<div className="px-6"><TableSkeleton rows={8} /></div>} errorTitle="Không tải được nhật ký"
          empty={<EmptyState title="Chưa có thay đổi nào" description="Thay đổi ở các mục quản trị sẽ được ghi tại đây." />}>
          {(data) => (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[820px] border-collapse">
                  <thead>
                    <tr><th className="th pl-6">Thời gian</th><th className="th">Người sửa</th><th className="th">Hành động</th><th className="th">Đối tượng</th><th className="th pr-6 text-right">Chi tiết</th></tr>
                  </thead>
                  <tbody>
                    {data.items.map((a) => <AuditRow key={a.id} a={a} open={expanded.has(a.id)} onToggle={() => toggle(a.id)} />)}
                  </tbody>
                </table>
              </div>
              <Pagination page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )}
        </AsyncView>
      </section>
    </>
  );
}
