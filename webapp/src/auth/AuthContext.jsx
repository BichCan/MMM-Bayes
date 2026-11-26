import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { authApi } from "../api/auth.js";
import { setUnauthorizedHandler } from "../api/client.js";
import { settingsApi } from "../api/settings.js";
import { setNumberFormat } from "../lib/format.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  const [offline, setOffline] = useState(false);
  const [expired, setExpired] = useState(false);

  const check = useCallback(() => {
    setReady(false);
    setOffline(false);
    authApi
      .currentUser()
      .then(async (r) => {
        try { setNumberFormat((await settingsApi.getSystem()).number_format); } catch {  }
        setUser(r.user);
      })
      .catch((err) => {
        setUser(null);
        setOffline(err?.status !== 401);
      })
      .finally(() => setReady(true));
  }, []);

  useEffect(check, [check]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser((u) => {
        if (u) setExpired(true);
        return null;
      });
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setUser(null);
    }
  }, []);

  const login = useCallback((u) => {
    setExpired(false);
    setUser(u);
  }, []);

  const value = useMemo(() => ({ user, setUser: login, ready, logout, offline, expired, retry: check }), [user, login, ready, logout, offline, expired, check]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth phải nằm trong AuthProvider");
  return ctx;
}

export function BootScreen() {
  return <div className="grid min-h-screen place-items-center bg-surface-page text-body text-ink-secondary">Đang khởi tạo…</div>;
}

function OfflineScreen({ onRetry }) {
  return (
    <div className="grid min-h-screen place-items-center bg-surface-page p-6 text-ink">
      <div role="alert" className="flex max-w-[440px] flex-col items-center gap-3 rounded-lg border border-line bg-surface-card p-8 text-center">
        <h1 className="m-0 text-section-title">Không kết nối được máy chủ</h1>
        <p className="m-0 text-body text-ink-secondary">Ứng dụng chưa hỏi được máy chủ nên không biết bạn đã đăng nhập hay chưa. Hãy kiểm tra máy chủ đang chạy rồi thử lại.</p>
        <button type="button" className="btn btn-primary" onClick={onRetry}>Thử lại</button>
      </div>
    </div>
  );
}

export function RequireAuth({ children }) {
  const { user, ready, offline, expired, retry } = useAuth();
  const location = useLocation();
  if (!ready) return <BootScreen />;
  if (offline) return <OfflineScreen onRetry={retry} />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search, expired }} />;
  return children;
}
