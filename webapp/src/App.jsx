import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, BootScreen, RequireAuth } from "./auth/AuthContext.jsx";
import RequireAdmin from "./pages/admin/RequireAdmin.jsx";
import { ShellLayout } from "./components/layout/AppShell.jsx";
import NetworkFeedback from "./components/ui/NetworkFeedback.jsx";
import ForgotPasswordPage from "./pages/auth/ForgotPasswordPage.jsx";
import LoginPage from "./pages/auth/LoginPage.jsx";
import RegisterPage from "./pages/auth/RegisterPage.jsx";
import ResetPasswordPage from "./pages/auth/ResetPasswordPage.jsx";
import VerifyEmailPage from "./pages/auth/VerifyEmailPage.jsx";
import { pageLoaders } from "./lib/pages.js";

const page = Object.fromEntries(Object.entries(pageLoaders).map(([k, load]) => [k, lazy(load)]));
const AdminApp = lazy(() => import("./pages/admin/AdminApp.jsx"));
const el = (name) => {
  const Page = page[name];
  return <Page />;
};

export default function App() {
  return (
    <BrowserRouter>
      <NetworkFeedback />
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />

          <Route element={<RequireAuth><ShellLayout /></RequireAuth>}>
            <Route path="/overview" element={el("overview")} />
            <Route path="/projects" element={el("projects")} />
            <Route path="/files" element={el("files")} />
            <Route path="/activity" element={el("activity")} />
            <Route path="/settings" element={el("settings")} />

            <Route path="/projects/:projectId/upload" element={el("upload")} />
            <Route path="/projects/:projectId/quality" element={el("quality")} />
            <Route path="/projects/:projectId/features" element={el("features")} />
            <Route path="/projects/:projectId/model" element={el("model")} />
            <Route path="/projects/:projectId/report" element={el("report")} />
            <Route path="/projects/:projectId/optimize" element={el("optimize")} />

            <Route path="*" element={el("notFound")} />
          </Route>

          <Route
            path="/admin/*"
            element={
              <RequireAuth>
                <RequireAdmin>
                  <Suspense fallback={<BootScreen />}>
                    <AdminApp />
                  </Suspense>
                </RequireAdmin>
              </RequireAuth>
            }
          />

          <Route path="/projects/:projectId" element={<Navigate to="upload" replace />} />
          <Route path="/" element={<Navigate to="/overview" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
