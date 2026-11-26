import { icons } from "../layout/Icons.jsx";
import { PROJECT_STATUS } from "../layout/routes.js";

const ICON = {
  draft: icons.draft,
  processing: icons.spinner,
  warning: icons.warning,
  completed: icons.check,
  error: icons.error,
};

const COLOR = {
  draft: "text-ink-secondary",
  processing: "text-brand",
  warning: "text-warning-text",
  completed: "text-good-text",
  error: "text-critical-text",
};

export default function StatusPill({ status }) {
  const st = PROJECT_STATUS[status];
  if (!st) return null;
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-label ${COLOR[status]}`}>
      {ICON[status]}
      {st.short}
    </span>
  );
}
