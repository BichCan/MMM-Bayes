import { useState } from "react";
import { PRIOR_SCOPES, PRIOR_SOURCES, PRIOR_STATUSES, TRANSFORM_KINDS, adminApi } from "../../../api/admin.js";
import { icons } from "../../../components/layout/Icons.jsx";
import { AsyncView, EmptyState, TableSkeleton } from "../../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../../components/ui/ConfirmDialog.jsx";
import { useApi } from "../../../hooks/useApi.js";
import { formatNumber } from "../../../lib/format.js";
import { ActionMessage, FilterSelect, Pagination, SearchBox, distributionText, useDebounced } from "../ui.jsx";
import ImportPriorsDialog from "./ImportPriorsDialog.jsx";
import PriorForm from "./PriorForm.jsx";

const PAGE_SIZE = 50;
const STATUS_CLASS = { active: "text-good-text", draft: "text-warning-text", archived: "text-ink-muted" };
const fmt = (v) => formatNumber(v, { max: Math.abs(v) < 1 ? 3 : 2 });

const putBody = (p, patch) => ({
  name: p.name, category_id: p.category?.id, target: p.target, distribution: p.distribution, params: p.params,
  scope: p.scope, industry: p.industry, channel: p.channel, source: p.source, status: p.status, description: p.description, ...patch,
});

function scopeText(p) {
  const where = [p.industry, p.channel].filter(Boolean).join(", ");
  return where ? `${PRIOR_SCOPES[p.scope] ?? p.scope}: ${where}` : (PRIOR_SCOPES[p.scope] ?? p.scope);
}

function PriorRow({ p, onEdit, onDelete }) {
  const s = p.summary;
  return (
    <tr>
      <td className="td pl-6">
        <div className="flex flex-col">
          <span className="font-medium">{p.name}</span>
          <span className="font-mono text-caption text-ink-secondary [overflow-wrap:anywhere]">{p.code}</span>
        </div>
      </td>
      <td className="td text-data">{p.category?.name}</td>
      <td className="td font-mono text-data">{p.target}</td>
      <td className="td whitespace-nowrap font-mono text-data">{distributionText(p.distribution, p.params)}</td>
      <td className="td whitespace-nowrap font-mono text-data">{s ? <>{fmt(s.median)} <span className="text-ink-muted">({fmt(s.hdi_low)} đến {fmt(s.hdi_high)})</span></> : "Không có"}</td>
      <td className="td text-data">{scopeText(p)}</td>
      <td className="td text-data">{PRIOR_SOURCES[p.source] ?? p.source}</td>
      <td className={`td text-label ${STATUS_CLASS[p.status] ?? ""}`}>{PRIOR_STATUSES[p.status] ?? p.status}</td>
      <td className="td text-data">
        {p.used_by?.length ? p.used_by.map((u) => <span key={`${u.kind}-${u.code}`} className="tag mr-1">{TRANSFORM_KINDS[u.kind] ?? u.kind} {u.code}</span>) : <span className="text-ink-muted">Chưa dùng</span>}
      </td>
      <td className="td pr-6">
        <div className="flex justify-end gap-1">
          <button type="button" className="btn-icon" title="Sửa" aria-label={`Sửa ${p.code}`} onClick={() => onEdit(p)}>{icons.pencil}</button>
          <button type="button" className="btn-icon" title="Xóa" aria-label={`Xóa ${p.code}`} onClick={() => onDelete(p)}>{icons.trash}</button>
        </div>
      </td>
    </tr>
  );
}

function PriorsTable({ data, onEdit, onDelete }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[1180px] border-collapse">
        <thead>
          <tr>
            <th className="th pl-6">Prior</th><th className="th">Phân loại</th><th className="th">Tham số áp dụng</th><th className="th">Phân phối</th>
            <th className="th">Trung vị (HDI 94%)</th><th className="th">Phạm vi</th><th className="th">Nguồn</th><th className="th">Trạng thái</th>
            <th className="th">Dùng bởi</th><th className="th pr-6 text-right">Thao tác</th>
          </tr>
        </thead>
        <tbody>{data.items.map((p) => <PriorRow key={p.id} p={p} onEdit={onEdit} onDelete={onDelete} />)}</tbody>
      </table>
    </div>
  );
}

function DeletePriorDialog({ prior, onClose, onDone }) {
  const [mode, setMode] = useState("delete");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function confirm() {
    setBusy(true);
    setError("");
    try {
      if (mode === "delete") await adminApi.priors.remove({ params: { id: prior.id } });
      else await adminApi.priors.update({ params: { id: prior.id }, body: putBody(prior, { status: "archived" }) });
      onDone(mode === "delete" ? `Đã xóa ${prior.code}.` : `Đã chuyển ${prior.code} sang lưu trữ.`);
    } catch (err) {
      if (err.status === 409 && mode === "delete") {
        setMode("archive");
        setError(`${err.message} Bạn có thể chuyển prior sang lưu trữ: prior không còn hiện để chọn nhưng các lần fit cũ vẫn tái lập được.`);
      } else setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const archive = mode === "archive";
  return (
    <ConfirmDialog open title={archive ? `Chuyển ${prior.code} sang lưu trữ?` : `Xóa prior ${prior.code}?`} busy={busy} error={error}
      confirmLabel={archive ? "Chuyển sang lưu trữ" : "Xóa"} busyLabel={archive ? "Đang lưu…" : "Đang xóa…"} onConfirm={confirm} onCancel={() => !busy && onClose()}>
      {archive ? "Prior sẽ có trạng thái Lưu trữ." : "Prior bị xóa khỏi danh mục. Các lần fit đã chạy vẫn giữ bản chụp prior lúc fit."}
    </ConfirmDialog>
  );
}

export default function PriorsCatalog({ categories, distributions, onChanged }) {
  const [q, setQ] = useState("");
  const [filters, setFilters] = useState({ category_id: "", status: "", source: "", scope: "" });
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [importing, setImporting] = useState(false);
  const [message, setMessage] = useState(null);
  const query = useDebounced(q.trim());
  const list = useApi(
    (o) => adminApi.priors.list({ ...o, query: { q: query, ...filters, page, page_size: PAGE_SIZE } }),
    [query, filters.category_id, filters.status, filters.source, filters.scope, page],
    { isEmpty: (d) => d.items.length === 0 },
  );
  const setFilter = (key) => (value) => { setFilters((f) => ({ ...f, [key]: value })); setPage(1); };
  const refresh = (text) => { setMessage(text ? { type: "ok", text } : null); list.reload(); onChanged(); };
  const canEdit = categories.length > 0 && distributions.length > 0;

  return (
    <section className="card flex flex-col p-0 pb-5">
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 pt-5">
        <h2 className="m-0 text-section-title">Danh mục prior</h2>
        <div className="flex flex-wrap items-center gap-2">
          <ActionMessage message={message} />
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setImporting(true)}>{icons.download}Nhập CSV prior học được</button>
          <button type="button" className="btn btn-primary btn-sm" disabled={!canEdit} title={canEdit ? undefined : "Cần có phân loại và danh mục phân phối"} onClick={() => setEditing({ prior: null })}>{icons.plus}Thêm prior</button>
        </div>
      </div>
      <div className="flex flex-wrap items-end gap-3 px-6 pb-4 pt-3">
        <SearchBox label="Tìm prior" placeholder="Mã, tên, tham số, ngành, kênh" value={q} onChange={(v) => { setQ(v); setPage(1); }} />
        <FilterSelect label="Phân loại" value={filters.category_id} options={Object.fromEntries(categories.map((c) => [c.id, c.name]))} onChange={setFilter("category_id")} />
        <FilterSelect label="Trạng thái" value={filters.status} options={PRIOR_STATUSES} onChange={setFilter("status")} />
        <FilterSelect label="Nguồn" value={filters.source} options={PRIOR_SOURCES} onChange={setFilter("source")} />
        <FilterSelect label="Phạm vi" value={filters.scope} options={PRIOR_SCOPES} onChange={setFilter("scope")} />
      </div>
      <AsyncView query={list} loading={<div className="px-6"><TableSkeleton rows={8} /></div>} errorTitle="Không tải được danh mục prior"
        empty={<EmptyState title="Không có prior phù hợp" description="Thử đổi từ khóa hoặc bỏ bớt bộ lọc." />}>
        {(data) => (
          <>
            <PriorsTable data={data} onEdit={(p) => setEditing({ prior: p })} onDelete={(p) => setDeleting(p)} />
            <Pagination page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
          </>
        )}
      </AsyncView>
      {editing && canEdit && (
        <PriorForm key={editing.prior?.id ?? "new"} open prior={editing.prior} categories={categories} distributions={distributions}
          onClose={() => setEditing(null)} onSaved={() => { setEditing(null); refresh(editing.prior ? "Đã lưu prior." : "Đã thêm prior."); }} />
      )}
      {deleting && <DeletePriorDialog prior={deleting} onClose={() => setDeleting(null)} onDone={(text) => { setDeleting(null); refresh(text); }} />}
      {importing && <ImportPriorsDialog open onClose={() => setImporting(false)} onImported={() => refresh("")} />}
    </section>
  );
}
