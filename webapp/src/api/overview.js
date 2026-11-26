import { endpoint } from "./client.js";
import { projects, workersStatus } from "./mocks/data.js";

export const overviewApi = {
  get: endpoint({
    implemented: true,
    path: "/api/overview",
    mock: () => {
      const list = Object.values(projects);
      const count = (s) => list.filter((p) => p.status === s).length;
      const running = list.find((p) => p.status === "processing");
      return {
        projects_total: list.length,
        by_status: {
          completed: count("completed"),
          processing: count("processing"),
          draft: count("draft"),
          warning: count("warning"),
          error: count("error"),
        },
        trusted_projects: count("completed"),
        running_fits: workersStatus.running_jobs,
        running_fit_project: running ? { id: running.id, name: running.name, progress: 0.62 } : null,
        needs_attention: { data_warnings: count("warning"), errors: count("error") },
      };
    },
  }),
};
