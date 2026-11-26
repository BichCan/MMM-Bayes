import { useState } from "react";
import { authApi } from "../../api/auth.js";

const TONE_CLASS = { good: "text-good-text", warning: "text-warning-text", critical: "text-critical-text" };
const SENT_TEXT = "Đã gửi lại email xác minh. Liên kết mới có hiệu lực 24 giờ.";
const ALREADY_TEXT = "Email này đã được xác minh.";
const TOO_MANY_REQUESTS = 429;

export default function ResendVerification({ label = "Gửi lại email xác minh", buttonClassName = "btn btn-secondary", className = "flex flex-col gap-1.5", onAlreadyVerified }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  async function resend() {
    setBusy(true);
    setResult(null);
    try {
      const r = await authApi.resendVerification();
      if (r?.alreadyVerified) {
        setResult({ tone: "good", text: ALREADY_TEXT });
        onAlreadyVerified?.();
      } else {
        setResult({ tone: "good", text: SENT_TEXT });
      }
    } catch (err) {
      setResult({ tone: err?.status === TOO_MANY_REQUESTS ? "warning" : "critical", text: err?.message || "Không gửi lại được email xác minh." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={className}>
      <button type="button" className={buttonClassName} disabled={busy} aria-busy={busy || undefined} onClick={resend}>
        {busy ? "Đang gửi…" : label}
      </button>
      {result && (
        <span role={result.tone === "critical" ? "alert" : "status"} className={`text-caption ${TONE_CLASS[result.tone]}`}>
          {result.text}
        </span>
      )}
    </div>
  );
}
