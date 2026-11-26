import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { icons } from "./Icons.jsx";
import { PROJECT_STATUS } from "./routes.js";

const STATUS_ICON = {
  draft: icons.draft,
  processing: icons.spinner,
  warning: <span className="inline-flex text-warning-text">{icons.warning}</span>,
  completed: <span className="inline-flex text-good-text">{icons.check}</span>,
  error: <span className="inline-flex text-critical-text">{icons.error}</span>,
};

function initials(user) {
  const name = (user?.fullName || user?.full_name || user?.email || "").trim();
  if (!name) return "?";
  const parts = name.split(/[\s@.]+/).filter(Boolean);
  return ((parts[0]?.[0] || "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export default function Topbar({ crumbs = [], status = "none", user, onLogout }) {
  const st = PROJECT_STATUS[status];
  const menuRef = useRef(null);

  useEffect(() => {
    const close = (focus) => {
      const el = menuRef.current;
      if (!el?.open) return;
      el.open = false;
      if (focus) el.querySelector("summary")?.focus();
    };
    const onDown = (ev) => { if (!menuRef.current?.contains(ev.target)) close(false); };
    const onKey = (ev) => { if (ev.key === "Escape") close(true); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  return (
    <header className="box-border flex min-h-[56px] w-full flex-wrap items-center gap-4 border-b border-line bg-surface-card px-6 py-2 text-ink">
      <nav aria-label="Đường dẫn" className="min-w-0 flex-[1_1_320px]">
        <ol className="m-0 flex list-none flex-wrap items-center gap-1.5 p-0 text-[13px] leading-[18px]">
          {crumbs.map((c, i) => {
            const last = i === crumbs.length - 1;
            return (
              <li key={`${c.label}-${i}`} className="inline-flex items-center gap-1.5">
                {i > 0 && <span aria-hidden="true" className="text-line-strong">/</span>}
                {c.to && !last ? (
                  <Link to={c.to} className="text-ink-secondary no-underline hover:text-ink">{c.label}</Link>
                ) : (
                  <span className={last ? "font-semibold text-ink" : "text-ink-secondary"} aria-current={last ? "page" : undefined}>
                    {c.label}
                  </span>
                )}
              </li>
            );
          })}
        </ol>
      </nav>
      {st && (
        <span role="status" className="inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1 text-caption font-medium" style={{ color: st.text, background: st.bg }}>
          {STATUS_ICON[status]}
          {st.label}
        </span>
      )}
      <details ref={menuRef} className="relative">
        <summary
          aria-label="Tài khoản"
          className="inline-flex h-9 w-9 cursor-pointer list-none items-center justify-center rounded-full bg-brand text-label font-semibold text-brand-on [&::-webkit-details-marker]:hidden"
        >
          {initials(user)}
        </summary>
        <div className="absolute right-0 z-20 mt-2 flex w-56 flex-col gap-1 rounded-lg border border-line bg-surface-card p-2 shadow-pop">
          <span className="truncate px-2 py-1 text-caption text-ink-secondary">{user?.email}</span>
          <Link to="/settings" className="rounded-md px-2 py-2 text-label text-ink no-underline hover:bg-surface-sunken">Cài đặt tài khoản</Link>
          {user?.role === "admin" && (
            <Link to="/admin" className="rounded-md px-2 py-2 text-label text-ink no-underline hover:bg-surface-sunken">Quản trị</Link>
          )}
          {onLogout && (
            <button type="button" onClick={onLogout} className="rounded-md border-0 bg-transparent px-2 py-2 text-left text-label text-critical-text hover:bg-surface-sunken">
              Đăng xuất
            </button>
          )}
        </div>
      </details>
    </header>
  );
}
