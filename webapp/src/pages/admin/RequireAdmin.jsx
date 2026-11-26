import { Link } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext.jsx";

function NoAccess() {
  return (
    <div className="grid min-h-screen place-items-center bg-surface-page p-6 text-ink">
      <div role="alert" className="flex max-w-[440px] flex-col items-center gap-3 rounded-lg border border-line bg-surface-card p-8 text-center">
        <h1 className="m-0 text-section-title">Bạn không có quyền vào khu quản trị</h1>
        <p className="m-0 text-body text-ink-secondary">Khu này chỉ dành cho tài khoản quản trị. Nếu cần quyền, hãy liên hệ người quản trị hệ thống.</p>
        <Link to="/overview" className="btn btn-primary">Về trang tổng quan</Link>
      </div>
    </div>
  );
}

export default function RequireAdmin({ children }) {
  const { user } = useAuth();
  if (user?.role !== "admin") return <NoAccess />;
  return children;
}
