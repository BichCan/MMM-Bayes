import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { authApi } from "../../api/auth.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { passwordRules } from "../../lib/password.js";
import AuthLayout, { Field, FormError, PasswordInput, PasswordRuleList } from "./AuthLayout.jsx";
import ResendVerification from "./ResendVerification.jsx";

function VerifyEmail({ email, onContinue, onChangeEmail }) {
  return (
    <div className="card flex flex-col gap-4 p-7">
      <span aria-hidden="true" className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-brand-tint">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#0e5e5a" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="5" width="18" height="14" rx="2" /><polyline points="3 7 12 13 21 7" />
        </svg>
      </span>
      <h1 className="m-0 text-[20px] font-semibold leading-7">Tài khoản đã được tạo</h1>
      <p className="m-0 text-body text-ink-secondary">
        Chúng tôi đã gửi liên kết xác minh tới <strong className="font-semibold text-ink">{email}</strong>, có hiệu lực trong 24 giờ. Bạn vẫn dùng được ứng dụng ngay bây giờ và có thể xác minh sau.
      </p>
      <p className="m-0 text-data text-ink-secondary">Không thấy thư? Hãy kiểm tra cả thư mục Spam hoặc Quảng cáo.</p>
      <button type="button" className="btn btn-primary min-h-[44px] w-full" onClick={onContinue}>Vào ứng dụng</button>
      <ResendVerification label="Gửi lại email" buttonClassName="btn btn-secondary min-h-[44px] w-full" />
      <button type="button" className="border-0 bg-transparent p-0 text-center text-caption text-brand underline" onClick={onChangeEmail}>Đăng ký bằng email khác</button>
    </div>
  );
}

export default function RegisterPage() {
  const { setUser, logout } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ fullName: "", email: "", password: "", confirm: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const rules = passwordRules(form.password);
  const mismatch = form.confirm.length > 0 && form.confirm !== form.password;

  async function submit(e) {
    e.preventDefault();
    if (!form.fullName.trim() || !form.email.trim()) return setError("Hãy nhập họ tên và email.");
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) return setError("Email chưa đúng định dạng (ví dụ ban@congty.vn).");
    if (!rules.every((r) => r.ok)) return setError("Mật khẩu chưa đạt đủ quy tắc bên dưới.");
    if (form.password !== form.confirm) return setError("Mật khẩu nhập lại chưa khớp.");
    setBusy(true);
    setError("");
    try {
      const { user } = await authApi.register({ fullName: form.fullName.trim(), email: form.email.trim(), password: form.password });
      setUser(user);
      setCreated(user.email || form.email.trim());
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (created) {
    return (
      <div className="grid min-h-screen place-items-center bg-surface-page px-6 py-12 font-sans text-ink">
        <div className="w-full max-w-[400px]">
          <VerifyEmail email={created} onContinue={() => navigate("/overview", { replace: true })} onChangeEmail={async () => { await logout(); setCreated(null); }} />
        </div>
      </div>
    );
  }

  return (
    <AuthLayout formWidth={420}>
      <header className="flex flex-col gap-1.5">
        <h1 className="m-0 text-[22px] font-semibold leading-8 tracking-[-0.01em]">Tạo tài khoản</h1>
        <p className="m-0 text-body text-ink-secondary">
          Đã có tài khoản? <Link to="/login" className="font-medium text-brand">Đăng nhập</Link>
        </p>
      </header>

      <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
        <FormError>{error}</FormError>
        <Field id="fullName" label="Họ và tên">
          <input id="fullName" className="field min-h-[44px]" autoComplete="name" value={form.fullName} onChange={set("fullName")} />
        </Field>
        <Field id="email" label="Email">
          <input id="email" type="email" spellCheck={false} className="field min-h-[44px]" autoComplete="email" placeholder="ban@congty.vn" value={form.email} onChange={set("email")} />
        </Field>
        <Field
          id="password"
          label="Mật khẩu"
          hint={<PasswordRuleList id="password-rules" rules={rules} />}
        >
          <PasswordInput id="password" autoComplete="new-password" value={form.password} onChange={set("password")} describedBy="password-rules" />
        </Field>
        <Field id="confirm" label="Nhập lại mật khẩu" hint={mismatch ? <span className="text-caption text-critical-text">Chưa khớp với mật khẩu ở trên.</span> : null}>
          <PasswordInput id="confirm" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} invalid={mismatch} />
        </Field>
        <button type="submit" className="btn btn-primary min-h-[44px] w-full" disabled={busy}>
          {busy ? "Đang tạo tài khoản…" : "Tạo tài khoản"}
        </button>
      </form>
    </AuthLayout>
  );
}
