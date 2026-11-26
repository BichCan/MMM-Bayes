import { endpoint } from "./client.js";
import { activity, projects } from "./mocks/data.js";

export const ACTIVITY_TYPES = {
  data: "Dữ liệu",
  decision: "Quyết định",
  fit: "Fit",
  export: "Xuất",
};

export function logActivity({ type, action, detail = null, project_id = null, result = "saved" }) {
  activity.unshift({ id: Date.now() + Math.random(), at: new Date().toISOString(), type, action, detail, project_id, result });
}

const WINDOW_DAYS = { 7: 7, 30: 30 };

export const activityApi = {
  list: endpoint({
    path: "/api/activity",
    implemented: true,
    mock: ({ query }) => {
      let rows = [...activity];
      if (query.type) rows = rows.filter((a) => a.type === query.type);
      if (query.project) rows = rows.filter((a) => String(a.project_id) === String(query.project));
      const days = WINDOW_DAYS[query.days];
      if (days) rows = rows.filter((a) => Date.now() - new Date(a.at).getTime() <= days * 86_400_000);
      rows.sort((a, b) => new Date(b.at) - new Date(a.at));
      if (query.limit) rows = rows.slice(0, Number(query.limit));
      return rows.map((a) => ({ ...a, project_name: projects[a.project_id]?.name ?? null }));
    },
  }),
};

export function activityToCsv(rows) {
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const head = ["Thời điểm", "Loại", "Thao tác", "Chi tiết", "Dự án", "Kết quả"];
  const lines = rows.map((a) => [a.at, ACTIVITY_TYPES[a.type] ?? a.type, a.action, a.detail, a.project_name, a.result].map(esc).join(","));
  return "﻿" + [head.map(esc).join(","), ...lines].join("\r\n");
}
