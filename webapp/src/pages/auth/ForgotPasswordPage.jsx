import { useState } from "react";
import { Link } from "react-router-dom";
import { authApi } from "../../api/auth.js";
import AuthLayout, { Field, FormError } from "./AuthLayout.jsx";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sentTo, setSentTo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [resent, setResent] = useState(false);

  async function send(address) {
    setBusy(true);
    setError("");
    try {
      await authApi.requestPasswordReset(address);
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function submit(e) {
    e.preventDefault();
    const address = email.trim();
    if (!EMAIL_RE.test(address)) return setError("Hãy nhập một địa chỉ email hợp lệ.");
    if (await send(address)) {
      setResent(false);
      setSentTo(address);
    }
  }

  async function resend() {
    setResent(false);
    if (await send(sentTo)) setResent(true);
  }

  function useAnotherEmail() {
    setSentTo("");
    setResent(false);
    setError("");
  }

  return (
    <AuthLayout>
      <h1 className="m-0 text-[20px] font-semibold leading-7">Đặt lại mật khẩu</h1>
      {sentTo ? (
        <div className="flex flex-col gap-4">
          <p className="m-0 text-body text-ink-secondary">
            Nếu <strong className="font-semibold text-ink">{sentTo}</strong> đã đăng ký, chúng tôi đã gửi tới đó một liên kết đặt lại mật khẩu, có hiệu lực trong 30 phút.
          </p>
          <p className="m-0 text-data text-ink-secondary">Không thấy thư? Hãy kiểm tra cả thư mục Spam hoặc Quảng cáo, hoặc gửi lại sau ít phút.</p>
          <FormError>{error}</FormError>
          {resent && <p role="status" className="m-0 text-data text-good-text">Đã gửi lại liên kết.</p>}
          <div className="flex flex-col gap-2">
            <button type="button" className="btn btn-secondary min-h-[44px] w-full" disabled={busy} onClick={resend}>
              {busy ? "Đang gửi…" : "Gửi lại"}
            </button>
            <button type="button" className="border-0 bg-transparent p-0 text-center text-data text-brand underline" onClick={useAnotherEmail}>Dùng email khác</button>
          </div>
        </div>
      ) : (
        <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
          <p className="m-0 text-body text-ink-secondary">Nhập email đã đăng ký. Chúng tôi gửi liên kết đặt lại, có hiệu lực 30 phút.</p>
          <Field id="email" label="Email" hint={error ? <span id="email-err" role="alert" className="text-caption text-critical-text">{error}</span> : null}>
            <input
              id="email"
              type="email"
              spellCheck={false}
              className={`field min-h-[44px] ${error ? "border-critical-text" : ""}`}
              autoComplete="email"
              placeholder="ban@congty.vn"
              value={email}
              aria-invalid={!!error || undefined}
              aria-describedby={error ? "email-err" : undefined}
              onChange={(e) => { setEmail(e.target.value); setError(""); }}
            />
          </Field>
          <button type="submit" className="btn btn-primary min-h-[44px] w-full" disabled={busy}>
            {busy ? "Đang gửi…" : "Gửi liên kết"}
          </button>
        </form>
      )}
      <Link to="/login" className="text-center text-data text-brand">Quay lại đăng nhập</Link>
    </AuthLayout>
  );
}
