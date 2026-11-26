import { useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { authApi } from "../../api/auth.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import AuthLayout, { Field, FormError, PasswordInput } from "./AuthLayout.jsx";

export default function LoginPage() {
  const { setUser } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const emailRef = useRef(null);
  const [error, setError] = useState("");
  const [bad, setBad] = useState({ email: false, password: false });
  const [busy, setBusy] = useState(false);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    const email = form.email.trim();
    const emailBad = !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    if (emailBad || !form.password) {
      setBad({ email: emailBad, password: !form.password });
      setError(!email && !form.password ? "Hãy nhập email và mật khẩu." : emailBad ? (email ? "Email chưa đúng định dạng (ví dụ ban@congty.vn)." : "Hãy nhập email.") : "Hãy nhập mật khẩu.");
      (emailBad ? emailRef.current : document.getElementById("password"))?.focus();
      return;
    }
    setBad({ email: false, password: false });
    setBusy(true);
    setError("");
    try {
      const { user } = await authApi.login({ email: form.email.trim(), password: form.password });
      setUser(user);
      navigate(location.state?.from || "/overview", { replace: true });
    } catch (err) {
      setError(err.message);
      const wrongPassword = err?.status === 401;
      setBad({ email: false, password: wrongPassword });
      if (wrongPassword) document.getElementById("password")?.focus();
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout>
      <header className="flex flex-col gap-1.5">
        <h1 className="m-0 text-[22px] font-semibold leading-8 tracking-[-0.01em]">Đăng nhập</h1>
        <p className="m-0 text-body text-ink-secondary">
          Chưa có tài khoản? <Link to="/register" className="font-medium text-brand">Đăng ký</Link>
        </p>
      </header>

      {location.state?.expired && !error && <p role="status" className="m-0 rounded-md border border-warning-text bg-warning-bg p-3 text-data">Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục ở trang bạn đang mở.</p>}

      <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
        <FormError>{error}</FormError>
        <Field id="email" label="Email">
          <input ref={emailRef} id="email" type="email" spellCheck={false} className={`field min-h-[44px] ${bad.email ? "border-critical-text" : ""}`} aria-invalid={bad.email || undefined} autoComplete="email" placeholder="ban@congty.vn" value={form.email} onChange={set("email")} />
        </Field>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="password" className="text-label">Mật khẩu</label>
          <PasswordInput id="password" autoComplete="current-password" value={form.password} onChange={set("password")} invalid={bad.password} />
          <Link to="/forgot-password" className="self-end text-data text-brand">Quên mật khẩu?</Link>
        </div>
        <button type="submit" className="btn btn-primary min-h-[44px] w-full" disabled={busy}>
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
      </form>
    </AuthLayout>
  );
}
