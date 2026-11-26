import { useState } from "react";
import { settingsApi } from "../../api/settings.js";
import { PASSWORD_MAX, PASSWORD_MIN } from "../../lib/password.js";
import { PasswordInput } from "../auth/AuthLayout.jsx";
import { Row, Section } from "./SettingsParts.jsx";

const EMPTY = { current: "", next: "", confirm: "" };

function validate(f) {
  const out = {};
  if (!f.current) out.current = "Nhập mật khẩu hiện tại.";
  if (f.next.length < PASSWORD_MIN || f.next.length > PASSWORD_MAX) out.next = `Mật khẩu mới phải dài từ ${PASSWORD_MIN} đến ${PASSWORD_MAX} ký tự.`;
  else if (f.current && f.next === f.current) out.next = "Mật khẩu mới phải khác mật khẩu hiện tại.";
  if (!f.confirm) out.confirm = "Nhập lại mật khẩu mới.";
  else if (f.confirm !== f.next) out.confirm = "Mật khẩu nhập lại không khớp.";
  return out;
}

function serverErrors(err) {
  if (err?.status === 403) return { current: err.message };
  if (err?.status === 400) return { next: err.message };
  return { form: err?.message || "Không đổi được mật khẩu." };
}

export default function ChangePasswordSection() {
  const [form, setForm] = useState(EMPTY);
  const [submitted, setSubmitted] = useState(false);
  const [server, setServer] = useState({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const clientErrors = validate(form);
  const shown = submitted ? clientErrors : {};
  const errors = { current: server.current || shown.current, next: server.next || shown.next, confirm: shown.confirm };

  const set = (key) => (e) => {
    const value = e.target.value;
    setDone(false);
    setServer((s) => ({ ...s, [key]: undefined, form: undefined }));
    setForm((f) => ({ ...f, [key]: value }));
  };

  async function submit(e) {
    e.preventDefault();
    setSubmitted(true);
    setDone(false);
    setServer({});
    if (Object.keys(clientErrors).length) return;
    setBusy(true);
    try {
      await settingsApi.changePassword({ body: { current_password: form.current, new_password: form.next } });
      setForm(EMPTY);
      setSubmitted(false);
      setDone(true);
    } catch (err) {
      setServer(serverErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="Đổi mật khẩu" hint={`Mật khẩu mới dài từ ${PASSWORD_MIN} đến ${PASSWORD_MAX} ký tự và khác mật khẩu hiện tại.`}>
      <form onSubmit={submit} noValidate>
        <Row label="Mật khẩu hiện tại" htmlFor="pw_current" error={errors.current}>
          <PasswordInput id="pw_current" className="" autoComplete="current-password" required value={form.current} onChange={set("current")} invalid={!!errors.current} describedBy={errors.current ? "pw_current-err" : undefined} />
        </Row>
        <Row label="Mật khẩu mới" htmlFor="pw_new" error={errors.next}>
          <PasswordInput id="pw_new" className="" autoComplete="new-password" required value={form.next} onChange={set("next")} invalid={!!errors.next} describedBy={errors.next ? "pw_new-err" : undefined} />
        </Row>
        <Row label="Nhập lại mật khẩu mới" htmlFor="pw_confirm" error={errors.confirm}>
          <PasswordInput id="pw_confirm" className="" autoComplete="new-password" required value={form.confirm} onChange={set("confirm")} invalid={!!errors.confirm} describedBy={errors.confirm ? "pw_confirm-err" : undefined} />
        </Row>
        {server.form && <p role="alert" className="m-0 mt-3 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{server.form}</p>}
        <div className="mt-3 flex items-center justify-end gap-3 border-t border-line pt-3">
          {done && <span role="status" className="text-data text-good-text">Đã đổi mật khẩu.</span>}
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Đang đổi…" : "Đổi mật khẩu"}</button>
        </div>
      </form>
    </Section>
  );
}
