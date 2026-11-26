import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { authApi } from "../../api/auth.js";
import { BootScreen, useAuth } from "../../auth/AuthContext.jsx";
import { passwordRules } from "../../lib/password.js";
import { AuthFrame, Field, FormError, PasswordInput, PasswordRuleList } from "./AuthLayout.jsx";

const TITLE = "m-0 text-[20px] font-semibold leading-7";

function MissingToken() {
  return (
    <>
      <h1 className={TITLE}>Thiếu liên kết đặt lại</h1>
      <p className="m-0 text-body text-ink-secondary">
        Trang này cần mở từ liên kết trong email đặt lại mật khẩu. Liên kết có thể đã bị cắt khi sao chép; hãy mở lại từ thư hoặc yêu cầu một liên kết mới.
      </p>
      <Link to="/forgot-password" className="btn btn-primary min-h-[44px] w-full">Yêu cầu liên kết mới</Link>
    </>
  );
}

function Done({ loggedIn }) {
  return (
    <>
      <h1 className={TITLE}>Đã đặt lại mật khẩu</h1>
      <p role="status" className="m-0 text-body text-ink-secondary">
        Mật khẩu mới đã có hiệu lực. {loggedIn ? "Lần đăng nhập sau, hãy dùng mật khẩu mới." : "Hãy đăng nhập bằng mật khẩu mới."}
      </p>
      <Link to={loggedIn ? "/overview" : "/login"} className="btn btn-primary min-h-[44px] w-full">
        {loggedIn ? "Vào ứng dụng" : "Đăng nhập"}
      </Link>
    </>
  );
}

export default function ResetPasswordPage() {
  const { user, ready } = useAuth();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [form, setForm] = useState({ password: "", confirm: "" });
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  if (!ready) return <BootScreen />;

  const rules = passwordRules(form.password);
  const rulesOk = rules.every((r) => r.ok);
  const mismatch = form.confirm.length > 0 && form.confirm !== form.password;
  const passwordError = submitted && !rulesOk ? "Mật khẩu chưa đạt đủ quy tắc bên dưới." : "";
  const confirmError = mismatch ? "Chưa khớp với mật khẩu ở trên." : submitted && !form.confirm ? "Nhập lại mật khẩu mới." : "";

  const set = (key) => (e) => {
    const value = e.target.value;
    setError("");
    setForm((f) => ({ ...f, [key]: value }));
  };

  async function submit(e) {
    e.preventDefault();
    setSubmitted(true);
    if (!rulesOk || !form.confirm || mismatch) return;
    setBusy(true);
    setError("");
    try {
      await authApi.confirmPasswordReset(token, form.password);
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  let body;
  if (!token) body = <MissingToken />;
  else if (done) body = <Done loggedIn={!!user} />;
  else body = (
    <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
      <h1 className={TITLE}>Đặt mật khẩu mới</h1>
      <p className="m-0 text-body text-ink-secondary">Chọn mật khẩu mới cho tài khoản của bạn. Liên kết trong email có hiệu lực 30 phút.</p>
      {error && (
        <div className="flex flex-col gap-2">
          <FormError>{error}</FormError>
          <Link to="/forgot-password" className="text-data text-brand">Yêu cầu liên kết mới</Link>
        </div>
      )}
      <Field
        id="password"
        label="Mật khẩu mới"
        hint={
          <>
            {passwordError && <span id="password-err" role="alert" className="text-caption text-critical-text">{passwordError}</span>}
            <PasswordRuleList id="password-rules" rules={rules} />
          </>
        }
      >
        <PasswordInput
          id="password"
          autoComplete="new-password"
          required
          value={form.password}
          onChange={set("password")}
          invalid={!!passwordError}
          describedBy={passwordError ? "password-err password-rules" : "password-rules"}
        />
      </Field>
      <Field id="confirm" label="Nhập lại mật khẩu mới" hint={confirmError ? <span id="confirm-err" role="alert" className="text-caption text-critical-text">{confirmError}</span> : null}>
        <PasswordInput id="confirm" autoComplete="new-password" required value={form.confirm} onChange={set("confirm")} invalid={!!confirmError} describedBy={confirmError ? "confirm-err" : undefined} />
      </Field>
      <button type="submit" className="btn btn-primary min-h-[44px] w-full" disabled={busy}>
        {busy ? "Đang lưu…" : "Đặt mật khẩu mới"}
      </button>
      <Link to={user ? "/overview" : "/login"} className="text-center text-data text-brand">{user ? "Quay lại ứng dụng" : "Quay lại đăng nhập"}</Link>
    </form>
  );

  return <AuthFrame formWidth={420}>{body}</AuthFrame>;
}
