import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { BootScreen, useAuth } from "../../auth/AuthContext.jsx";
import { icons } from "../../components/layout/Icons.jsx";

export default function AuthLayout({ formWidth = 400, children }) {
  const { user, ready } = useAuth();
  if (!ready) return <BootScreen />;
  if (user) return <Navigate to="/overview" replace />;
  return <AuthFrame formWidth={formWidth}>{children}</AuthFrame>;
}

export function AuthFrame({ formWidth = 400, children }) {
  return (
    <div className="flex min-h-screen flex-col items-center bg-surface-page px-4 py-10 font-sans text-ink sm:py-16">
      <div className="flex w-full flex-1 flex-col justify-center gap-6" style={{ maxWidth: formWidth }}>
        <div className="flex items-center gap-2.5">
          <span aria-hidden="true" className="inline-flex h-8 w-8 items-center justify-center rounded-md bg-brand">{icons.logo}</span>
          <span className="text-[18px] font-semibold leading-6">BayesMix</span>
        </div>
        <main className="card flex flex-col gap-6 p-7">{children}</main>
      </div>
    </div>
  );
}

export function GoogleButton({ label, onClick }) {
  return (
    <button type="button" className="btn btn-secondary min-h-[44px] w-full" onClick={onClick}>
      <span aria-hidden="true" className="inline-block h-[18px] w-[18px] rounded-sm border border-dashed border-line-strong" />
      {label}
    </button>
  );
}

export function OrDivider({ children }) {
  return (
    <div className="flex items-center gap-3" aria-hidden="true">
      <span className="h-px flex-1 bg-line" />
      <span className="text-caption text-ink-muted">{children}</span>
      <span className="h-px flex-1 bg-line" />
    </div>
  );
}

export function FormError({ children }) {
  if (!children) return null;
  return (
    <div role="alert" className="flex gap-2.5 rounded-md border border-critical-text bg-critical-bg p-3 text-data">
      <span aria-hidden="true" className="mt-0.5 shrink-0 text-critical-text">{icons.error}</span>
      <span>{children}</span>
    </div>
  );
}

export function PasswordRuleList({ id, rules }) {
  return (
    <div id={id} className="flex flex-col gap-1 pt-1">
      {rules.map((r) => (
        <span key={r.label} className={`flex items-center gap-2 text-caption ${r.ok ? "text-good-text" : "text-warning-text"}`}>
          <span aria-hidden="true" className="inline-flex w-3.5 shrink-0 justify-center">{r.ok ? icons.check : icons.draft}</span>
          <span>{r.label}<span className="sr-only">{r.ok ? ": đạt" : ": chưa đạt"}</span></span>
          {r.extra && <span className="text-ink-muted">{r.extra}</span>}
        </span>
      ))}
    </div>
  );
}

export function PasswordInput({ id, value, onChange, autoComplete, invalid, describedBy, required, className = "min-h-[44px]" }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <input
        id={id}
        type={shown ? "text" : "password"}
        className={`field ${className} pr-12 ${invalid ? "border-critical-text" : ""}`}
        autoComplete={autoComplete}
        value={value}
        onChange={onChange}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        aria-required={required || undefined}
      />
      <button
        type="button"
        className="btn-icon absolute right-1 top-1/2 -translate-y-1/2"
        aria-label={shown ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
        aria-pressed={shown}
        onClick={() => setShown((s) => !s)}
      >
        {shown ? ICON_OFF : ICON_ON}
      </button>
    </div>
  );
}

const ICON_ON = (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" />
  </svg>
);
const ICON_OFF = (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
    <line x1="1" y1="1" x2="23" y2="23" />
  </svg>
);

export function Field({ id, label, hint, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-label">{label}</label>
      {children}
      {hint}
    </div>
  );
}

export function useCountdown(seconds = 0) {
  const [left, setLeft] = useState(seconds);
  useEffect(() => {
    if (left <= 0) return undefined;
    const t = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  return [left, setLeft];
}

export { Link };
