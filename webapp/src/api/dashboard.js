import { endpoint } from "./client.js";

const overview = endpoint({ path: "/api/dashboard/overview", implemented: true });

export function fetchDashboardOverview() {
  return overview();
}
