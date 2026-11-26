import { activityApi } from "../api/activity.js";
import { cachedAt } from "../api/client.js";
import { datasetsApi } from "../api/datasets.js";
import { featuresApi } from "../api/features.js";
import { filesApi } from "../api/files.js";
import { modelApi } from "../api/model.js";
import { overviewApi } from "../api/overview.js";
import { hierarchyApi, projectsApi } from "../api/projects.js";
import { qualityApi } from "../api/quality.js";
import { settingsApi } from "../api/settings.js";
import { pageLoaders } from "./pages.js";

const INTENT_MS = 120;
const FRESH_MS = 30_000;

const REQUESTS = {
  overview: () => [[overviewApi.get, {}], [projectsApi.list, { query: { limit: 5 } }], [activityApi.list, { query: { limit: 6 } }]],
  upload: (id) => [[datasetsApi.forProject, { params: { id } }], [projectsApi.getCompanyProfile, { params: { id } }], [hierarchyApi.catalog, {}], [filesApi.list, {}]],
  quality: (id) => [
    [datasetsApi.forProject, { params: { id } }],
    [qualityApi.structural, { params: { id } }],
    [qualityApi.reliability, { params: { id } }],
    [qualityApi.missing, { params: { id } }],
    [qualityApi.outliers, { params: { id }, query: { method: "iqr", k: 3 } }],
    [qualityApi.actions, { params: { id } }],
  ],
  features: (id) => [
    [datasetsApi.forProject, { params: { id } }],
    [featuresApi.anomalies, { params: { id } }],
    [featuresApi.events.list, { params: { id } }],
    [featuresApi.transforms.get, { params: { id } }],
  ],
  model: (id) => [
    [datasetsApi.forProject, { params: { id } }],
    [modelApi.fits, { params: { id } }],
    [modelApi.runningJob, { params: { id } }],
    [modelApi.latestResult, { params: { id } }],
    [modelApi.config, { params: { id } }],
    [settingsApi.getSystem, {}],
  ],
  report: (id) => [[modelApi.latestResult, { params: { id } }]],
  optimize: (id) => [[modelApi.latestResult, { params: { id } }]],
};

function warm(page, projectId) {
  pageLoaders[page]?.().catch(() => {});
  for (const [call, opts] of REQUESTS[page]?.(projectId) ?? []) {
    if (Date.now() - cachedAt(call.url(opts)) < FRESH_MS) continue;
    call({ ...opts, background: true }).catch(() => {});
  }
}

export function prefetchProps(page, projectId) {
  let timer = null;
  const start = () => {
    clearTimeout(timer);
    timer = setTimeout(() => warm(page, projectId), INTENT_MS);
  };
  const cancel = () => clearTimeout(timer);
  return { onMouseEnter: start, onFocus: start, onMouseLeave: cancel, onBlur: cancel };
}
