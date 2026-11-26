import { Suspense, createContext, useContext, useEffect, useLayoutEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext.jsx";
import { LoadingBlock } from "../ui/AsyncState.jsx";
import Nav from "./Nav.jsx";
import Topbar from "./Topbar.jsx";

const ShellContext = createContext(null);
const DEFAULT_SHELL = { mode: "global", active: undefined, crumbs: [], status: "none", aside: null, notFound: false };

function NotFoundProject() {
  return (
    <section className="card flex flex-col items-center gap-3 px-6 py-12 text-center">
      <h1 className="m-0 text-page-title">Không tìm thấy dự án</h1>
      <p className="m-0 max-w-[460px] text-body text-ink-secondary">Dự án này không tồn tại, đã bị xóa, hoặc không thuộc tài khoản của bạn.</p>
      <Link to="/projects" className="btn btn-primary">Về danh sách dự án</Link>
    </section>
  );
}

export function ShellLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [shell, setShell] = useState(DEFAULT_SHELL);
  const [menuOpen, setMenuOpen] = useState(false);
  const { mode, active, crumbs, status, aside, notFound } = shell;
  const shownCrumbs = notFound ? [{ label: "Dự án", to: "/projects" }, { label: "Không tìm thấy" }] : crumbs;
  const pageName = notFound ? "Không tìm thấy dự án" : crumbs?.[crumbs.length - 1]?.label;
  const context = !notFound && crumbs?.length > 2 ? crumbs[crumbs.length - 2].label : null;

  useEffect(() => {
    document.title = [pageName, context, "BayesMix"].filter(Boolean).join(" – ");
  }, [pageName, context]);
  useEffect(() => setMenuOpen(false), [location.pathname]);

  return (
    <ShellContext.Provider value={setShell}>
      <div className="flex min-h-screen flex-wrap bg-surface-page font-sans text-ink">
        <div className="flex w-full items-center justify-between border-b border-line bg-surface-card px-4 py-2 lg:hidden">
          <span className="text-label font-semibold">BayesMix</span>
          <button type="button" className="btn btn-secondary btn-sm" aria-expanded={menuOpen} aria-controls="main-nav" onClick={() => setMenuOpen((v) => !v)}>
            {menuOpen ? "Đóng menu" : "Menu"}
          </button>
        </div>
        <div id="main-nav" className={`${menuOpen ? "flex" : "hidden"} w-full max-w-full lg:flex lg:w-auto lg:flex-[1_1_248px] lg:max-w-[248px]`}>
          <Nav mode={notFound ? "global" : mode} active={active} />
        </div>
        <div className="flex min-w-0 flex-[999_1_720px] flex-col">
          <Topbar crumbs={shownCrumbs} status={notFound ? "none" : status} user={user} onLogout={logout} />
          <div className="flex flex-1 flex-wrap">
            {aside && !notFound && <div className="flex max-w-full flex-[1_1_300px] lg:max-w-[300px]">{aside}</div>}
            <main className="box-border flex w-full min-w-0 max-w-[1240px] flex-[999_1_600px] flex-col p-8">
              {notFound && <NotFoundProject />}
              <div key={location.pathname} className={`page-enter flex flex-col gap-6 ${notFound ? "hidden" : ""}`}>
                <Suspense fallback={<LoadingBlock label="Đang mở trang" lines={4} />}>
                  <Outlet />
                </Suspense>
              </div>
            </main>
          </div>
        </div>
      </div>
    </ShellContext.Provider>
  );
}

export default function AppShell({ mode = "global", active, crumbs, status = "none", aside = null, notFound = false, children }) {
  const setShell = useContext(ShellContext);
  useLayoutEffect(() => {
    setShell?.({ mode, active, crumbs, status, aside, notFound });
  });
  if (!setShell) throw new Error("AppShell phải nằm trong ShellLayout (layout route trong App.jsx).");
  return notFound ? null : children;
}

export function PageHeader({ title, description, eyebrow, actions }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex flex-col gap-1">
        {eyebrow && <span className="text-caption text-ink-muted">{eyebrow}</span>}
        <h1 className="m-0 text-page-title">{title}</h1>
        {description && <p className="m-0 text-body text-ink-secondary">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}
