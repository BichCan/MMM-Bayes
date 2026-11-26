import { useState } from "react";
import AppShell, { PageHeader } from "../components/layout/AppShell.jsx";
import { AsyncView } from "../components/ui/AsyncState.jsx";
import ConfirmDialog from "../components/ui/ConfirmDialog.jsx";
import { useAuth } from "../auth/AuthContext.jsx";
import { authApi } from "../api/auth.js";
import { settingsApi } from "../api/settings.js";
import { icons } from "../components/layout/Icons.jsx";
import { useApi } from "../hooks/useApi.js";
import { setNumberFormat } from "../lib/format.js";
import { PasswordInput } from "./auth/AuthLayout.jsx";
import ResendVerification from "./auth/ResendVerification.jsx";
import ChangePasswordSection from "./settings/ChangePasswordSection.jsx";
import { Row, Section, invalidProps } from "./settings/SettingsParts.jsx";

const toPercent = (p) => String(Math.round(p * 1000) / 10).replace(".", ",");
const num = (s) => (String(s).trim() === "" ? NaN : Number(String(s).replace(",", ".")));

const RHAT_MAX_ALLOWED = 1.5;
const RHAT_DEFAULT = 1.01;
const ESS_DEFAULT = 400;
const DIV_DEFAULT = 0;
const ADMIN_ONLY_NOTE = "Chỉ quản trị viên được đổi các cài đặt này.";

function validate(d, { canEditSystem }) {
  const out = {};
  if (!d.full_name.trim()) out.full_name = "Tên hiển thị không được để trống.";
  if (!/^\S+@\S+\.\S+$/.test(d.email.trim())) out.email = "Email chưa đúng định dạng.";
  if (!canEditSystem) return out;
  const r = num(d.rhat_max);
  if (!(r > 1 && r <= RHAT_MAX_ALLOWED)) out.rhat_max = "Phải lớn hơn 1 và không quá 1,5.";
  const e = num(d.ess_min);
  if (!(Number.isInteger(e) && e >= 1)) out.ess_min = "Phải là số nguyên từ 1 trở lên.";
  const v = num(d.divergences_max);
  if (!(Number.isInteger(v) && v >= 0)) out.divergences_max = "Phải là số nguyên không âm.";
  const h = num(d.hdi_percent);
  if (!(h > 50 && h < 100)) out.hdi_percent = "Phải nằm giữa 50 và 100.";
  return out;
}

function toDraft({ account, system, defaults }) {
  return {
    full_name: account.full_name,
    email: account.email,
    parallel_fits: String(system.parallel_fits),
    browser_notifications: system.browser_notifications,
    number_format: system.number_format,
    rhat_max: String(defaults.rhat_max).replace(".", ","),
    ess_min: String(defaults.ess_min),
    divergences_max: String(defaults.divergences_max),
    hdi_percent: toPercent(defaults.hdi_prob),
  };
}

function accountFieldError(err, emailChanged) {
  if (emailChanged && (err?.status === 403 || err?.status === 400) && /mật khẩu/i.test(err.message)) return { current_password: err.message };
  if (err?.status === 409) return { email: err.message };
  return null;
}

function EmailVerificationStatus({ verified, sentTo, onAlreadyVerified }) {
  if (verified === true) {
    return (
      <span className="flex items-center gap-1.5 text-caption text-good-text">
        <span aria-hidden="true" className="inline-flex">{icons.check}</span>
        Email đã xác minh
      </span>
    );
  }
  if (verified !== false) return null;
  return (
    <div className="flex flex-col gap-2">
      <span className="flex items-start gap-1.5 text-caption text-warning-text">
        <span aria-hidden="true" className="mt-0.5 inline-flex">{icons.warning}</span>
        <span role={sentTo ? "status" : undefined}>
          {sentTo
            ? `Đã gửi email xác minh tới ${sentTo}. Hãy bấm liên kết trong thư (hiệu lực 24 giờ) để xác minh địa chỉ mới.`
            : "Email chưa xác minh. Hãy bấm liên kết trong email xác minh đã gửi tới địa chỉ này."}
        </span>
      </span>
      <ResendVerification buttonClassName="btn btn-secondary btn-sm self-start" onAlreadyVerified={onAlreadyVerified} />
    </div>
  );
}

function SettingsForm({ initial, dataDir, onReload }) {
  const { user, setUser } = useAuth();
  const canEditSystem = user?.role === "admin";
  const [saved, setSaved] = useState(initial);
  const [draft, setDraft] = useState(toDraft(initial));
  const [currentPassword, setCurrentPassword] = useState("");
  const [verifySentTo, setVerifySentTo] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [wipe, setWipe] = useState(false);
  const [wiping, setWiping] = useState(false);
  const [wipeError, setWipeError] = useState("");

  const dirty = JSON.stringify(draft) !== JSON.stringify(toDraft(saved));
  const set = (key) => (e) => {
    const value = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    setDone(false);
    setFieldErrors((f) => ({ ...f, [key]: undefined }));
    setDraft((d) => ({ ...d, [key]: value }));
  };

  const emailChanged = draft.email.trim() !== saved.account.email;
  const errors = validate(draft, { canEditSystem });
  const invalid = Object.keys(errors).length > 0 || (emailChanged && !currentPassword);
  const shownErrors = { ...errors, email: errors.email || fieldErrors.email, current_password: fieldErrors.current_password };
  const loosened = num(draft.rhat_max) > RHAT_DEFAULT || num(draft.ess_min) < ESS_DEFAULT || num(draft.divergences_max) > DIV_DEFAULT;
  const accountDirty = draft.full_name !== saved.account.full_name || draft.email !== saved.account.email;
  const systemDirty = canEditSystem && ["parallel_fits", "browser_notifications", "number_format"].some((k) => String(draft[k]) !== String(toDraft(saved)[k]));
  const defaultsDirty = canEditSystem && ["rhat_max", "ess_min", "divergences_max", "hdi_percent"].some((k) => draft[k] !== toDraft(saved)[k]);

  async function saveAccount() {
    const body = { full_name: draft.full_name.trim(), email: draft.email.trim() };
    const account = await settingsApi.putAccount({ body: emailChanged ? { ...body, current_password: currentPassword } : body });
    setUser({ ...user, fullName: account.full_name, email: account.email, ...(emailChanged ? { isVerified: false } : {}) });
    if (emailChanged) {
      setVerifySentTo(account.email);
      refreshUser();
    }
    setCurrentPassword("");
    return account;
  }

  function refreshUser() {
    authApi
      .currentUser()
      .then((r) => setUser(r.user))
      .catch(() => {  });
  }

  async function save() {
    if (invalid) return;
    setBusy(true);
    setError("");
    setFieldErrors({});
    setDone(false);
    let next = saved;
    const ok = [];
    let stage = "";
    try {
      if (defaultsDirty) {
        stage = "defaults";
        const defaults = await settingsApi.putModelDefaults({
          body: { rhat_max: num(draft.rhat_max), ess_min: num(draft.ess_min), divergences_max: num(draft.divergences_max), hdi_prob: num(draft.hdi_percent) / 100 },
        });
        next = { ...next, defaults };
        ok.push("ngưỡng chẩn đoán");
      }
      if (accountDirty) {
        stage = "account";
        next = { ...next, account: await saveAccount() };
        ok.push("tài khoản");
      }
      if (systemDirty) {
        stage = "system";
        const system = await settingsApi.putSystem({
          body: { parallel_fits: draft.parallel_fits, browser_notifications: draft.browser_notifications, number_format: draft.number_format },
        });
        next = { ...next, system };
        setNumberFormat(system.number_format);
        ok.push("hệ thống");
      }
      setSaved(next);
      setDraft(toDraft(next));
      setDone(true);
    } catch (err) {
      setSaved(next);
      setDraft((d) => ({ ...toDraft(next), ...Object.fromEntries(Object.entries(d).filter(([k]) => !(ok.length && toDraft(next)[k] === d[k])) ) }));
      const savedPart = ok.length ? `Đã lưu: ${ok.join(", ")}. ` : "";
      const inline = stage === "account" ? accountFieldError(err, emailChanged) : null;
      if (inline) setFieldErrors(inline);
      if (inline) setError(savedPart ? `${savedPart}Tài khoản chưa lưu được, xem lỗi ở mục Tài khoản.` : "");
      else setError(`${savedPart}Chưa lưu được phần còn lại: ${err.message}`);
    } finally {
      setBusy(false);
    }
  }

  function resetDraft() {
    setDraft(toDraft(saved));
    setCurrentPassword("");
    setFieldErrors({});
    setError("");
  }

  async function wipeAll() {
    setWiping(true);
    setWipeError("");
    try {
      await settingsApi.deleteAllData();
      setWipe(false);
      onReload();
    } catch (err) {
      setWipeError(err.message);
    } finally {
      setWiping(false);
    }
  }

  return (
    <>
      <Section title="Tài khoản">
        <Row label="Tên hiển thị" hint="Dùng trong nhật ký hoạt động và báo cáo xuất" htmlFor="full_name" error={errors.full_name}>
          <input id="full_name" className="field" value={draft.full_name} {...invalidProps("full_name", errors.full_name)} onChange={set("full_name")} />
        </Row>
        <Row label="Email" htmlFor="email" error={shownErrors.email}>
          <input id="email" type="email" className="field" autoComplete="email" spellCheck={false} value={draft.email} {...invalidProps("email", shownErrors.email)} onChange={set("email")} />
          {!emailChanged && <EmailVerificationStatus verified={user?.isVerified} sentTo={verifySentTo} onAlreadyVerified={refreshUser} />}
        </Row>
        {emailChanged && (
          <Row label="Mật khẩu hiện tại" hint="Bắt buộc khi đổi email" htmlFor="current_password" error={shownErrors.current_password}>
            <PasswordInput
              id="current_password"
              className=""
              autoComplete="current-password"
              required
              value={currentPassword}
              onChange={(e) => { setCurrentPassword(e.target.value); setDone(false); setFieldErrors((f) => ({ ...f, current_password: undefined })); }}
              invalid={!!shownErrors.current_password}
              describedBy={shownErrors.current_password ? "current_password-err" : undefined}
            />
          </Row>
        )}
      </Section>

      <Section title="Hệ thống" hint="Các cài đặt trong nhóm này dùng chung cho toàn hệ thống: thay đổi ảnh hưởng mọi tài khoản." note={canEditSystem ? null : ADMIN_ONLY_NOTE}>
        <Row label="Thư mục lưu dữ liệu" hint="Nơi máy chủ lưu tệp gốc và kết quả fit" htmlFor="dir">
          <input id="dir" className="field bg-surface-sunken font-mono" readOnly value={dataDir} />
        </Row>
        <Row label="Số lần fit chạy song song" hint="Worker nền xếp hàng các lần còn lại" htmlFor="parallel">
          <select id="parallel" className="field" disabled={!canEditSystem} value={draft.parallel_fits} onChange={set("parallel_fits")}>
            <option value="1">1</option>
            <option value="2">2</option>
          </select>
        </Row>
        <Row label="Thông báo" htmlFor="notify">
          <label className="flex items-center gap-2.5 text-body">
            <input id="notify" type="checkbox" className="m-0 h-[18px] w-[18px] accent-brand disabled:cursor-not-allowed" disabled={!canEditSystem} checked={draft.browser_notifications} onChange={set("browser_notifications")} />
            Thông báo trình duyệt khi fit xong hoặc lỗi
          </label>
        </Row>
        <Row label="Định dạng số" htmlFor="numfmt">
          <select id="numfmt" className="field" disabled={!canEditSystem} value={draft.number_format} onChange={set("number_format")}>
            <option value="vi">1.234.567,89 (Việt Nam)</option>
            <option value="en">1,234,567.89</option>
          </select>
        </Row>
      </Section>

      <Section
        title="Ngưỡng chẩn đoán và báo cáo"
        hint={canEditSystem ? "Giá trị mặc định ban đầu theo thiết kế nghiên cứu. Bạn có thể đổi; mỗi lần đổi được ghi vào nhật ký hoạt động." : "Giá trị mặc định ban đầu theo thiết kế nghiên cứu; mỗi lần đổi được ghi vào nhật ký hoạt động."}
        note={canEditSystem ? null : ADMIN_ONLY_NOTE}
      >
        <Row label="R-hat tối đa" hint="Chẩn đoán đạt khi R-hat nhỏ hơn giá trị này" htmlFor="rhat" error={errors.rhat_max}>
          <input id="rhat" inputMode="decimal" className="field font-mono" disabled={!canEditSystem} value={draft.rhat_max} {...invalidProps("rhat", errors.rhat_max)} onChange={set("rhat_max")} />
        </Row>
        <Row label="ESS tối thiểu (bulk và tail)" hint="Đạt khi ESS lớn hơn hoặc bằng giá trị này" htmlFor="ess" error={errors.ess_min}>
          <input id="ess" inputMode="numeric" className="field font-mono" disabled={!canEditSystem} value={draft.ess_min} {...invalidProps("ess", errors.ess_min)} onChange={set("ess_min")} />
        </Row>
        <Row label="Divergence tối đa" htmlFor="div" error={errors.divergences_max}>
          <input id="div" inputMode="numeric" className="field font-mono" disabled={!canEditSystem} value={draft.divergences_max} {...invalidProps("div", errors.divergences_max)} onChange={set("divergences_max")} />
        </Row>
        <Row label="Khoảng tin cậy hiển thị (HDI, %)" hint="Mọi kết quả đều đi kèm khoảng này" htmlFor="hdi" error={errors.hdi_percent}>
          <input id="hdi" inputMode="decimal" className="field font-mono" disabled={!canEditSystem} value={draft.hdi_percent} {...invalidProps("hdi", errors.hdi_percent)} onChange={set("hdi_percent")} />
        </Row>
        {loosened && <p role="note" className="m-0 mt-2 rounded-md border border-warning-text bg-warning-bg p-3 text-caption">Ngưỡng đã nới so với mặc định (R-hat {String(RHAT_DEFAULT).replace(".", ",")}, ESS {ESS_DEFAULT}, divergence {DIV_DEFAULT}). Các lần fit sau dễ “đạt” hơn dù mô hình chưa hội tụ tốt; hãy ghi lại lý do trong báo cáo.</p>}
      </Section>

      {error && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{error}</p>}
      <div className="flex items-center justify-end gap-3">
        {done && <span role="status" className="text-data text-good-text">Đã lưu cài đặt</span>}
        <button type="button" className="btn btn-secondary" disabled={!dirty || busy} onClick={resetDraft}>Hủy thay đổi</button>
        <button type="button" className="btn btn-primary" disabled={!dirty || busy || invalid} onClick={save}>{busy ? "Đang lưu…" : "Lưu cài đặt"}</button>
      </div>

      <ChangePasswordSection />

      <section className="card flex flex-wrap items-center justify-between gap-4 border-critical-text">
        <div className="flex min-w-[260px] flex-[1_1_360px] flex-col gap-1">
          <h2 className="m-0 text-section-title text-critical-text">Xóa toàn bộ dữ liệu của tài khoản này</h2>
          <span className="text-caption text-ink-secondary">Xóa mọi dự án, tệp, kết quả fit và nhật ký của tài khoản này (tài khoản vẫn còn, dữ liệu của người khác không bị ảnh hưởng). Không thể hoàn tác; sẽ có hộp thoại xác nhận.</span>
        </div>
        <button type="button" className="btn btn-danger" onClick={() => { setWipeError(""); setWipe(true); }}>Xóa toàn bộ dữ liệu…</button>
      </section>

      <ConfirmDialog open={wipe} title="Xóa toàn bộ dữ liệu?" busy={wiping} error={wipeError} confirmLabel="Xóa toàn bộ" onConfirm={wipeAll} onCancel={() => setWipe(false)}>
        Mọi dự án, tệp CSV, kết quả fit và nhật ký của tài khoản này sẽ bị xóa vĩnh viễn. Không thể hoàn tác.
      </ConfirmDialog>
    </>
  );
}

export default function SettingsPage() {
  const query = useApi(
    async (o) => {
      const [account, system, defaults] = await Promise.all([settingsApi.getAccount(o), settingsApi.getSystem(o), settingsApi.getModelDefaults(o)]);
      return { account, system, defaults };
    },
    [],
  );

  return (
    <AppShell crumbs={[{ label: "Cài đặt" }]}>
      <PageHeader title="Cài đặt" />
      <div className="flex max-w-[960px] flex-col gap-6">
        <AsyncView query={query} errorTitle="Không tải được cài đặt">
          {(data) => <SettingsForm initial={data} dataDir={data.system.data_dir} onReload={query.reload} />}
        </AsyncView>
      </div>
    </AppShell>
  );
}
