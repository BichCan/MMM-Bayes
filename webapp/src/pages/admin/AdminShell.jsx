import { Suspense, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext.jsx";
import { icons } from "../../components/layout/Icons.jsx";
import Topbar from "../../components/layout/Topbar.jsx";
import { LoadingBlock } from "../../components/ui/AsyncState.jsx";
import { ADMIN_MODULES, moduleOf, moduleUrl } from "./modules.js";

const itemClass = (active) =>
  `flex items-center gap-2.5 rounded-md px-2.5 py-2 text-label no-underline ${
    active ? "bg-brand-tint text-brand" : "text-ink hover:bg-surface-sunken"
  }`;

function AdminNav() {
  return (
    <nav aria-label="Điều hướng quản trị"
      className="box-border flex w-full flex-col gap-4 border-r border-line bg-surface-page px-3 pb-5 pt-4 text-ink lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto">
      <Link to="/admin" className="flex h-10 items-center gap-2.5 px-2 text-ink no-underline">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-brand">{icons.logo}</span>
        <span className="flex flex-col">
          <span className="text-[16px] font-semibold leading-[20px] tracking-[-0.01em]">BayesMix</span>
          <span className="text-tiny text-ink-muted">Quản trị</span>
        </span>
      </Link>
      <div className="flex flex-col gap-0.5">
        {ADMIN_MODULES.map((m) => (
          <NavLink key={m.key} to={moduleUrl(m)} end={!m.path} className={({ isActive }) => itemClass(isActive)}>
            {m.icon}
            <span className="min-w-0">{m.label}</span>
          </NavLink>
        ))}
      </div>
      <Link to="/overview" className="mt-auto inline-flex items-center gap-1.5 rounded-md border border-line px-2.5 py-2 text-label text-ink-secondary no-underline hover:bg-surface-sunken hover:text-ink">
        {icons.back}
        Quay về ứng dụng
      </Link>
    </nav>
  );
}

export default function AdminShell() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const mod = moduleOf(location.pathname);
  const crumbs = mod.path ? [{ label: "Quản trị", to: "/admin" }, { label: mod.label }] : [{ label: "Quản trị" }];

  useEffect(() => {
    document.title = [mod.path ? mod.label : null, "Quản trị", "BayesMix"].filter(Boolean).join(" – ");
  }, [mod]);
  useEffect(() => setMenuOpen(false), [location.pathname]);

  return (
    <div className="flex min-h-screen flex-wrap bg-surface-page font-sans text-ink">
      <div className="flex w-full items-center justify-between border-b border-line bg-surface-card px-4 py-2 lg:hidden">
        <span className="text-label font-semibold">BayesMix, quản trị</span>
        <button type="button" className="btn btn-secondary btn-sm" aria-expanded={menuOpen} aria-controls="admin-nav" onClick={() => setMenuOpen((v) => !v)}>
          {menuOpen ? "Đóng menu" : "Menu"}
        </button>
      </div>
      <div id="admin-nav" className={`${menuOpen ? "flex" : "hidden"} w-full max-w-full lg:flex lg:w-auto lg:max-w-[248px] lg:flex-[1_1_248px]`}>
        <AdminNav />
      </div>
      <div className="flex min-w-0 flex-[999_1_720px] flex-col">
        <Topbar crumbs={crumbs} user={user} onLogout={logout} />
        <main className="box-border flex w-full min-w-0 max-w-[1320px] flex-1 flex-col p-8">
          <div key={location.pathname} className="page-enter flex flex-col gap-6">
            <Suspense fallback={<LoadingBlock label="Đang mở trang" lines={4} />}>
              <Outlet />
            </Suspense>
          </div>
        </main>
      </div>
    </div>
  );
}
