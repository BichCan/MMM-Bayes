import { ApiError, endpoint } from "./client.js";
import { activity, files, projects, settings } from "./mocks/data.js";
import { logActivity } from "./activity.js";
import { mockSessionUser } from "./auth.js";

const ADMIN_ONLY = "Chỉ quản trị viên được đổi cài đặt hệ thống.";
const requireMockAdmin = () => {
  if (mockSessionUser()?.role === "user") throw new ApiError(ADMIN_ONLY, { status: 403 });
};
const PASSWORD_MIN = 12;
const PASSWORD_MAX = 128;

export const settingsApi = {
  getAccount: endpoint({ path: "/api/settings/account", implemented: true, mock: () => {
      const u = mockSessionUser();
      return u ? { full_name: u.fullName, email: u.email } : settings.account;
    },
  }),
  putAccount: endpoint({
    method: "PUT",
    path: "/api/settings/account",
    implemented: true,
    mock: ({ body }) => {
      if (!body.full_name?.trim()) throw new ApiError("Tên hiển thị không được để trống.", { status: 400 });
      if (!/^\S+@\S+\.\S+$/.test(body.email || "")) throw new ApiError("Email không hợp lệ.", { status: 400 });
      const currentEmail = mockSessionUser()?.email ?? settings.account.email;
      if (body.email.trim() !== currentEmail && !body.current_password) {
        throw new ApiError("Nhập mật khẩu hiện tại để đổi email.", { status: 400 });
      }
      const emailChanged = body.email.trim() !== currentEmail;
      settings.account = { full_name: body.full_name.trim(), email: body.email.trim() };
      const session = mockSessionUser();
      const isVerified = emailChanged ? false : session?.isVerified ?? true;
      try { sessionStorage.setItem("mmm-mock-user", JSON.stringify({ ...session, fullName: settings.account.full_name, email: settings.account.email, isVerified })); } catch {  }
      return settings.account;
    },
  }),
  getSystem: endpoint({ path: "/api/settings/system", implemented: true, mock: () => settings.system }),
  putSystem: endpoint({
    method: "PUT",
    path: "/api/settings/system",
    implemented: true,
    mock: ({ body }) => {
      requireMockAdmin();
      settings.system = {
        ...settings.system,
        parallel_fits: Number(body.parallel_fits),
        browser_notifications: !!body.browser_notifications,
        number_format: body.number_format,
      };
      return settings.system;
    },
  }),
  getModelDefaults: endpoint({ path: "/api/settings/model-defaults", implemented: true, mock: () => settings.model_defaults }),
  putModelDefaults: endpoint({
    method: "PUT",
    path: "/api/settings/model-defaults",
    implemented: true,
    mock: ({ body }) => {
      requireMockAdmin();
      const { rhat_max, ess_min, divergences_max, hdi_prob } = body;
      if (!(rhat_max > 1 && rhat_max <= 1.5)) throw new ApiError("R-hat tối đa phải lớn hơn 1 và không quá 1,5.", { status: 400 });
      if (!(ess_min >= 1)) throw new ApiError("ESS tối thiểu phải từ 1 trở lên.", { status: 400 });
      if (!(Number.isInteger(divergences_max) && divergences_max >= 0)) throw new ApiError("Số divergence tối đa phải là số nguyên không âm.", { status: 400 });
      if (!(hdi_prob > 0.5 && hdi_prob < 1)) throw new ApiError("Mức HDI phải nằm giữa 50% và 100%.", { status: 400 });
      settings.model_defaults = { rhat_max, ess_min, divergences_max, hdi_prob };
      logActivity({
        type: "decision",
        action: "Đổi ngưỡng chẩn đoán và báo cáo",
        detail: `R-hat < ${rhat_max}, ESS ≥ ${ess_min}, divergence ≤ ${divergences_max}, HDI ${Math.round(hdi_prob * 100)}%`,
      });
      return settings.model_defaults;
    },
  }),
  changePassword: endpoint({
    method: "POST",
    path: "/api/settings/password",
    implemented: true,
    mock: ({ body }) => {
      if (!body.current_password) throw new ApiError("Mật khẩu hiện tại không đúng.", { status: 403 });
      const n = body.new_password?.length ?? 0;
      if (n < PASSWORD_MIN || n > PASSWORD_MAX) throw new ApiError("Mật khẩu mới phải dài từ 12 đến 128 ký tự.", { status: 400 });
      if (body.new_password === body.current_password) throw new ApiError("Mật khẩu mới phải khác mật khẩu hiện tại.", { status: 400 });
      return { ok: true };
    },
  }),
  deleteAllData: endpoint({
    method: "DELETE",
    path: "/api/data",
    implemented: true,
    mock: () => {
      for (const k of Object.keys(projects)) delete projects[k];
      files.length = 0;
      activity.length = 0;
      return {};
    },
  }),
};
