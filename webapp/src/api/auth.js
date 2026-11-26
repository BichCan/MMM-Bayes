import { ApiError, endpoint } from "./client.js";

const KEY = "mmm-mock-user";
const readUser = () => {
  try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; }
};
export const mockSessionUser = () => readUser();
const writeUser = (u) => {
  try { u ? sessionStorage.setItem(KEY, JSON.stringify(u)) : sessionStorage.removeItem(KEY); } catch {  }
  return u;
};
const demoUser = (email = "demo@mmm.local", fullName = "Người dùng thử") => ({ id: 0, email, fullName, role: "admin", isVerified: true });

const register = endpoint({
  method: "POST",
  path: "/api/auth/register",
  implemented: true,
  mock: ({ body }) => ({ user: writeUser({ ...demoUser(body.email, body.fullName), isVerified: false }) }),
});
const login = endpoint({
  method: "POST",
  path: "/api/auth/login",
  implemented: true,
  mock: ({ body }) => ({ user: writeUser(demoUser(body.email)) }),
});
const me = endpoint({
  path: "/api/auth/me",
  implemented: true,
  mock: () => {
    const user = readUser();
    if (!user) throw new ApiError("Chưa đăng nhập.", { status: 401 });
    return { user: { role: "admin", isVerified: true, ...user } };
  },
});
const logout = endpoint({
  method: "POST",
  path: "/api/auth/logout",
  implemented: true,
  mock: () => {
    writeUser(null);
    return {};
  },
});

const MOCK_PASSWORD_MIN = 12;
const MOCK_RESEND_GAP_MS = 60_000;
let lastMockResend = 0;
const mockToken = (token, message) => {
  if (!token || token === "expired") throw new ApiError(message, { status: 400 });
};

const passwordReset = endpoint({ method: "POST", path: "/api/auth/password-reset", implemented: true, mock: () => ({ ok: true }) });
const passwordResetConfirm = endpoint({
  method: "POST",
  path: "/api/auth/password-reset/confirm",
  implemented: true,
  mock: ({ body }) => {
    mockToken(body.token, "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.");
    if ((body.password?.length ?? 0) < MOCK_PASSWORD_MIN) throw new ApiError(`Mật khẩu phải có ít nhất ${MOCK_PASSWORD_MIN} ký tự.`, { status: 400 });
    return { ok: true };
  },
});
const verifyEmail = endpoint({
  method: "POST",
  path: "/api/auth/verify-email",
  implemented: true,
  mock: ({ body }) => {
    mockToken(body.token, "Liên kết xác minh không hợp lệ hoặc đã hết hạn.");
    const user = readUser();
    if (user) writeUser({ ...user, isVerified: true });
    return { ok: true, email: user?.email ?? "demo@mmm.local" };
  },
});
const resendVerification = endpoint({
  method: "POST",
  path: "/api/auth/verify-email/resend",
  implemented: true,
  mock: () => {
    const user = readUser();
    if (!user) throw new ApiError("Chưa đăng nhập.", { status: 401 });
    if (user.isVerified !== false) return { ok: true, alreadyVerified: true };
    if (Date.now() - lastMockResend < MOCK_RESEND_GAP_MS) throw new ApiError("Bạn vừa yêu cầu gửi lại. Hãy chờ một phút rồi thử lại.", { status: 429 });
    lastMockResend = Date.now();
    return { ok: true };
  },
});

export const authApi = {
  register: (details) => register({ body: details }),
  login: (credentials) => login({ body: credentials }),
  currentUser: () => me(),
  logout: () => logout({ body: {} }),
  requestPasswordReset: (email) => passwordReset({ body: { email } }),
  confirmPasswordReset: (token, password) => passwordResetConfirm({ body: { token, password } }),
  verifyEmail: (token) => verifyEmail({ body: { token } }),
  resendVerification: () => resendVerification({ body: {} }),
};
