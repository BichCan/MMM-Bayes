import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { authApi } from "../../api/auth.js";
import { BootScreen, useAuth } from "../../auth/AuthContext.jsx";
import { icons } from "../../components/layout/Icons.jsx";
import { AuthFrame, FormError } from "./AuthLayout.jsx";
import ResendVerification from "./ResendVerification.jsx";

const TITLE = "m-0 text-[20px] font-semibold leading-7";
const MISSING_TOKEN = "Thiếu mã xác minh trong liên kết. Hãy mở lại liên kết từ email, liên kết có thể đã bị cắt khi sao chép.";

function Success({ email, loggedIn }) {
  return (
    <>
      <span aria-hidden="true" className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-good-bg text-good-text">{icons.check}</span>
      <h1 className={TITLE}>Đã xác minh email</h1>
      <p role="status" className="m-0 text-body text-ink-secondary">
        {email ? <>Địa chỉ <strong className="font-semibold text-ink">{email}</strong> đã được xác minh.</> : "Email của bạn đã được xác minh."}
      </p>
      <Link to={loggedIn ? "/overview" : "/login"} className="btn btn-primary min-h-[44px] w-full">
        {loggedIn ? "Vào ứng dụng" : "Đăng nhập"}
      </Link>
    </>
  );
}

function Failure({ message, loggedIn }) {
  return (
    <>
      <h1 className={TITLE}>Chưa xác minh được email</h1>
      <FormError>{message}</FormError>
      {loggedIn ? (
        <>
          <p className="m-0 text-body text-ink-secondary">Liên kết xác minh có hiệu lực 24 giờ. Bạn có thể nhận một liên kết mới.</p>
          <ResendVerification buttonClassName="btn btn-primary min-h-[44px] w-full" />
          <Link to="/overview" className="text-center text-data text-brand">Vào ứng dụng</Link>
        </>
      ) : (
        <>
          <p className="m-0 text-body text-ink-secondary">Liên kết xác minh có hiệu lực 24 giờ. Đăng nhập rồi vào Cài đặt để gửi lại email xác minh.</p>
          <Link to="/login" className="btn btn-primary min-h-[44px] w-full">Đăng nhập</Link>
        </>
      )}
    </>
  );
}

export default function VerifyEmailPage() {
  const { user, ready, setUser } = useAuth();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [state, setState] = useState(() => (token ? { status: "loading" } : { status: "error", message: MISSING_TOKEN }));
  const started = useRef(false);
  const refreshed = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    authApi
      .verifyEmail(token)
      .then((r) => setState({ status: "success", email: r?.email || "" }))
      .catch((err) => setState({ status: "error", message: err?.message || "Không xác minh được email." }));
  }, [token]);

  useEffect(() => {
    if (state.status !== "success" || !user || user.isVerified || refreshed.current) return;
    refreshed.current = true;
    authApi
      .currentUser()
      .then((r) => setUser(r.user))
      .catch(() => {  });
  }, [state.status, user, setUser]);

  if (!ready) return <BootScreen />;

  let body;
  if (state.status === "loading") {
    body = (
      <div role="status" className="flex items-center gap-2.5 text-body text-ink-secondary">
        {icons.spinner}
        Đang xác minh email…
      </div>
    );
  } else if (state.status === "success") {
    body = <Success email={state.email} loggedIn={!!user} />;
  } else {
    body = <Failure message={state.message} loggedIn={!!user} />;
  }

  return <AuthFrame>{body}</AuthFrame>;
}
