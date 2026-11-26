import { files, projects } from "./data.js";

export const MOCK_COLUMNS = [
  { name: "date", dtype: "date", sample: "2024-03-01" },
  { name: "organisation_id", dtype: "text", sample: "org_4821" },
  { name: "revenue", dtype: "number", sample: "1284.50" },
  { name: "currency", dtype: "text", sample: "GBP" },
  { name: "google_search_spend", dtype: "number", sample: "212.40" },
  { name: "google_shopping_spend", dtype: "number", sample: "96.10" },
  { name: "google_pmax_spend", dtype: "number", sample: "148.75" },
  { name: "meta_facebook_spend", dtype: "number", sample: "301.00" },
  { name: "meta_instagram_spend", dtype: "number", sample: "88.20" },
  { name: "tiktok_spend", dtype: "number", sample: "64.90" },
  { name: "notes", dtype: "text", sample: "Khuyến mãi mùa hè" },
];

export const ROLE_LABELS = { date: "Ngày", revenue: "Doanh thu", discount: "Giảm giá" };

const CHANNEL_LABEL = {
  google_search_spend: "Google Search",
  google_shopping_spend: "Google Shopping",
  google_pmax_spend: "Google PMax",
  meta_facebook_spend: "Meta Facebook",
  meta_instagram_spend: "Meta Instagram",
  tiktok_spend: "TikTok",
};

export function suggestMapping() {
  return {
    date: "date",
    revenue: "revenue",
    discount: null,
    channels: Object.entries(CHANNEL_LABEL).map(([column, name], i) => ({ id: `ch${i + 1}`, name, column })),
    saved_at: null,
  };
}

export const datasets = {};
const byProject = {};

let nextId = 1;
export function createDataset(projectId, file) {
  const dataset = {
    id: nextId++,
    project_id: Number(projectId),
    file_id: file.id,
    file_name: file.name,
    encoding: "UTF-8",
    delimiter: ",",
    rows: file.rows ?? 21_840,
    columns: MOCK_COLUMNS,
    mapping: suggestMapping(),
    groups: [],
  };
  datasets[dataset.id] = dataset;
  byProject[projectId] = dataset.id;
  return dataset;
}

export const datasetOfProject = (projectId) => datasets[byProject[projectId]] ?? null;

export function detachDataset(projectId) {
  const id = byProject[projectId];
  delete datasets[id];
  delete byProject[projectId];
}

for (const f of files.filter((x) => x.project_id != null && projects[x.project_id])) {
  const d = createDataset(f.project_id, f);
  d.mapping.saved_at = new Date().toISOString();
}
