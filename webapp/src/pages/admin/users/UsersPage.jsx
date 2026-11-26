import { useCallback, useState } from "react";
import { adminApi } from "../../../api/admin.js";
import { useAuth } from "../../../auth/AuthContext.jsx";
import { icons } from "../../../components/layout/Icons.jsx";
import { AsyncView, EmptyState, TableSkeleton } from "../../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../../components/ui/ConfirmDialog.jsx";
import { useApi } from "../../../hooks/useApi.js";
import { formatDate, formatInt, relativeTime } from "../../../lib/format.js";
import { ActionMessage, AdminHeader, FilterSelect, GuardedButton, Pagination, SearchBox, YesNo, useDebounced } from "../ui.jsx";

const PAGE_SIZE = 20;
const ROLES = { admin: "Admin", user: "Người dùng" };
const STATUSES = { active: "Đang hoạt động", locked: "Đã khóa" };
const SELF_REASON = "Không thể tự rút quyền hoặc tự khóa tài khoản của chính mình.";

function actionCopy(action, u) {
  const who = u.full_name ? `${u.full_name} (${u.email})` : u.email;
  return {
    grant: { title: "Cấp quyền admin?", label: "Cấp quyền", busy: "Đang cấp…", body: `${who} sẽ vào được khu quản trị và sửa danh mục dùng chung cho mọi người.`, patch: { role: "admin" } },
    revoke: { title: "Rút quyền admin?", label: "Rút quyền", busy: "Đang rút…", body: `${who} sẽ mất quyền vào khu quản trị ngay lập tức.`, patch: { role: "user" } },
    lock: { title: "Khóa tài khoản?", label: "Khóa tài khoản", busy: "Đang khóa…", body: `${who} sẽ không đăng nhập được cho tới khi được mở khóa. Dữ liệu dự án vẫn được giữ.`, patch: { is_active: false } },
    unlock: { title: "Mở khóa tài khoản?", label: "Mở khóa", busy: "Đang mở…", body: `${who} sẽ đăng nhập lại được.`, patch: { is_active: true } },
  }[action];
}

function StatusCell({ active }) {
  return active
    ? <span className="text-label text-good-text">Đang hoạt động</span>
    : <span className="inline-flex items-center gap-1.5 text-label text-critical-text">{icons.lock}Đã khóa</span>;
}

function UserRow({ u, isSelf, onAction }) {
  const reason = isSelf ? SELF_REASON : "";
  return (
    <tr>
      <td className="td">
        <div className="flex flex-col">
          <span className="font-medium">{u.full_name || u.email}{isSelf && <span className="tag ml-2">Bạn</span>}</span>
          {u.full_name && <span className="text-caption text-ink-secondary">{u.email}</span>}
        </div>
      </td>
      <td className="td">{u.role === "admin" ? <span className="inline-flex items-center gap-1.5 text-label text-brand">{icons.admin}Admin</span> : <span className="text-label">Người dùng</span>}</td>
      <td className="td"><StatusCell active={u.is_active} /></td>
      <td className="td"><YesNo value={u.is_verified} yes="Đã xác minh" no="Chưa" /></td>
      <td className="td text-right font-mono">{formatInt(u.project_count)}</td>
      <td className="td whitespace-nowrap text-data">{formatDate(u.created_at)}</td>
      <td className="td whitespace-nowrap text-data">{u.last_login_at ? relativeTime(u.last_login_at) : "Chưa đăng nhập"}</td>
      <td className="td">
        <div className="flex flex-wrap justify-end gap-2">
          {u.role === "admin"
            ? <GuardedButton className="btn btn-secondary btn-sm" disabledReason={reason} onClick={() => onAction("revoke", u)}>Rút quyền admin</GuardedButton>
            : <GuardedButton className="btn btn-secondary btn-sm" onClick={() => onAction("grant", u)}>Cấp quyền admin</GuardedButton>}
          {u.is_active
            ? <GuardedButton className="btn btn-secondary btn-sm" disabledReason={reason} onClick={() => onAction("lock", u)}>Khóa</GuardedButton>
            : <GuardedButton className="btn btn-secondary btn-sm" onClick={() => onAction("unlock", u)}>Mở khóa</GuardedButton>}
        </div>
      </td>
    </tr>
  );
}

function UsersTable({ data, selfId, onAction }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[980px] border-collapse">
        <thead>
          <tr>
            <th className="th pl-6">Người dùng</th>
            <th className="th">Vai trò</th>
            <th className="th">Trạng thái</th>
            <th className="th">Xác minh email</th>
            <th className="th text-right">Dự án</th>
            <th className="th">Tạo ngày</th>
            <th className="th">Đăng nhập gần nhất</th>
            <th className="th pr-6 text-right">Thao tác</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((u) => <UserRow key={u.id} u={u} isSelf={String(u.id) === String(selfId)} onAction={onAction} />)}
        </tbody>
      </table>
    </div>
  );
}

export default function UsersPage() {
  const { user: me } = useAuth();
  const [q, setQ] = useState("");
  const [filters, setFilters] = useState({ role: "", status: "" });
  const [page, setPage] = useState(1);
  const [pending, setPending] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState(null);
  const query = useDebounced(q.trim());

  const list = useApi(
    (o) => adminApi.users.list({ ...o, query: { q: query, ...filters, page, page_size: PAGE_SIZE } }),
    [query, filters.role, filters.status, page],
    { isEmpty: (d) => d.items.length === 0 },
  );
  const setFilter = (key) => (value) => { setFilters((f) => ({ ...f, [key]: value })); setPage(1); };
  const close = useCallback(() => { if (!busy) { setPending(null); setError(""); } }, [busy]);
  const copy = pending ? actionCopy(pending.action, pending.user) : null;

  async function confirm() {
    setBusy(true);
    setError("");
    try {
      await adminApi.users.update({ params: { id: pending.user.id }, body: copy.patch });
      setMessage({ type: "ok", text: `Đã cập nhật ${pending.user.email}.` });
      setPending(null);
      list.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <AdminHeader title="Người dùng" description="Cấp hoặc rút quyền admin có hiệu lực ngay ở yêu cầu tiếp theo của người đó. Không thể tự rút quyền, tự khóa mình hoặc rút quyền admin cuối cùng." />
      <section className="card flex flex-col p-0 pb-5">
        <div className="flex flex-wrap items-end gap-3 px-6 pb-4 pt-5">
          <SearchBox label="Tìm người dùng" placeholder="Email hoặc tên" value={q} onChange={(v) => { setQ(v); setPage(1); }} />
          <FilterSelect label="Vai trò" value={filters.role} options={ROLES} onChange={setFilter("role")} />
          <FilterSelect label="Trạng thái" value={filters.status} options={STATUSES} onChange={setFilter("status")} />
          <ActionMessage message={message} />
        </div>
        <AsyncView query={list} loading={<div className="px-6"><TableSkeleton rows={8} /></div>} errorTitle="Không tải được danh sách người dùng"
          empty={<EmptyState title="Không có người dùng phù hợp" description="Thử đổi từ khóa hoặc bỏ bớt bộ lọc." />}>
          {(data) => (
            <>
              <UsersTable data={data} selfId={me?.id} onAction={(action, u) => { setMessage(null); setPending({ action, user: u }); }} />
              <Pagination page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )}
        </AsyncView>
      </section>
      <ConfirmDialog open={!!pending} title={copy?.title} confirmLabel={copy?.label} busyLabel={copy?.busy} busy={busy} error={error} onConfirm={confirm} onCancel={close}>
        {copy?.body}
      </ConfirmDialog>
    </>
  );
}
