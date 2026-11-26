import { Navigate, Route, Routes } from "react-router-dom";
import AdminShell from "./AdminShell.jsx";
import { ADMIN_MODULES } from "./modules.js";

export default function AdminApp() {
  return (
    <Routes>
      <Route element={<AdminShell />}>
        {ADMIN_MODULES.map(({ key, path, Component }) =>
          path ? <Route key={key} path={path} element={<Component />} /> : <Route key={key} index element={<Component />} />)}
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Route>
    </Routes>
  );
}
