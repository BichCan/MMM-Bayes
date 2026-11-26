export const pageLoaders = {
  overview: () => import("../pages/OverviewPage.jsx"),
  projects: () => import("../pages/ProjectsPage.jsx"),
  files: () => import("../pages/FilesPage.jsx"),
  activity: () => import("../pages/ActivityPage.jsx"),
  settings: () => import("../pages/SettingsPage.jsx"),
  upload: () => import("../pages/upload/UploadPage.jsx"),
  quality: () => import("../pages/quality/QualityPage.jsx"),
  features: () => import("../pages/features/FeaturesPage.jsx"),
  model: () => import("../pages/model/ModelPage.jsx"),
  report: () => import("../pages/report/ReportPage.jsx"),
  optimize: () => import("../pages/optimize/OptimizePage.jsx"),
  notFound: () => import("../pages/NotFoundPage.jsx"),
};
