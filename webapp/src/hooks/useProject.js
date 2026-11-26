import { useEffect } from "react";
import { projectsApi } from "../api/projects.js";
import { subscribe } from "../lib/bus.js";
import { useApi } from "./useApi.js";

const cache = new Map();

export function useProject(projectId) {
  const query = useApi(
    (o) => projectsApi.get({ ...o, params: { id: projectId } }).then((p) => { cache.set(String(projectId), p); return p; }),
    [projectId],
    { initialData: cache.get(String(projectId)) },
  );
  const { reload } = query;
  useEffect(() => subscribe("project", () => { reload(); }), [reload]);
  return query;
}

export const isProjectMissing = (query) => query.status === "error" && query.error?.status === 404;
