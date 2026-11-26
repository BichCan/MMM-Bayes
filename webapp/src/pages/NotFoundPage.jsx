import { Link, useLocation } from "react-router-dom";
import AppShell, { PageHeader } from "../components/layout/AppShell.jsx";
import { EmptyState } from "../components/ui/AsyncState.jsx";

export default function NotFoundPage() {
  const { pathname } = useLocation();
  return (
    <AppShell crumbs={[{ label: "Không tìm thấy trang" }]}>
      <PageHeader title="Không tìm thấy trang" />
      <section className="card">
        <EmptyState
          title="Trang này không tồn tại"
          description={
            <>
              Không có trang nào ở đường dẫn <span className="font-mono text-ink">{pathname}</span>. Có thể đường dẫn đã cũ hoặc gõ nhầm.
            </>
          }
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Link to="/overview" className="btn btn-primary">Về Tổng quan</Link>
              <Link to="/projects" className="btn btn-secondary">Xem Dự án</Link>
            </div>
          }
        />
      </section>
    </AppShell>
  );
}
