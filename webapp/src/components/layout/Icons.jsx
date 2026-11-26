const base = { fill: "none", stroke: "currentColor", strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };

export const icons = {
  logo: (
    <svg width="16" height="16" viewBox="0 0 24 24" {...base} stroke="#ffffff" strokeWidth="2.2">
      <g fill="#ffffff" fillOpacity="0.4" stroke="none">
        <rect x="1.5" y="16" width="5" height="6.5" rx="0.8" />
        <rect x="9.5" y="11" width="5" height="11.5" rx="0.8" />
        <rect x="17.5" y="7" width="5" height="15.5" rx="0.8" />
      </g>
      <path d="M1.5 15C7.5 13 11 7 22.5 3" />
    </svg>
  ),
  overview: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <rect x="3" y="3" width="7" height="9" rx="1" /><rect x="14" y="3" width="7" height="5" rx="1" />
      <rect x="14" y="12" width="7" height="9" rx="1" /><rect x="3" y="16" width="7" height="5" rx="1" />
    </svg>
  ),
  projects: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
    </svg>
  ),
  files: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><polyline points="14 2 14 8 20 8" />
    </svg>
  ),
  activity: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 14" />
    </svg>
  ),
  settings: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <line x1="4" y1="6" x2="20" y2="6" /><line x1="4" y1="12" x2="20" y2="12" /><line x1="4" y1="18" x2="20" y2="18" />
      <circle cx="9" cy="6" r="2" fill="#eef2f1" /><circle cx="15" cy="12" r="2" fill="#eef2f1" /><circle cx="8" cy="18" r="2" fill="#eef2f1" />
    </svg>
  ),
  back: (
    <svg width="14" height="14" viewBox="0 0 24 24" {...base} strokeWidth="2"><polyline points="15 18 9 12 15 6" /></svg>
  ),
  bell: (
    <svg width="20" height="20" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.73 21a2 2 0 0 1-3.46 0" />
    </svg>
  ),
  check: (
    <svg width="14" height="14" viewBox="0 0 24 24" {...base} strokeWidth="2.5"><polyline points="20 6 9 17 4 12" /></svg>
  ),
  spinner: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" strokeWidth="2.5" aria-hidden="true" className="animate-spin">
      <circle cx="12" cy="12" r="8" stroke="#b4c0bc" /><path d="M12 4a8 8 0 0 1 8 8" stroke="#0e5e5a" strokeLinecap="round" />
    </svg>
  ),
  warning: (
    <svg width="14" height="14" viewBox="0 0 24 24" {...base} strokeWidth="2">
      <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" /><line x1="12" y1="9" x2="12" y2="13" />
    </svg>
  ),
  draft: (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#5f6d6a" strokeWidth="2" aria-hidden="true">
      <circle cx="12" cy="12" r="8" strokeDasharray="3 3" />
    </svg>
  ),
  error: (
    <svg width="14" height="14" viewBox="0 0 24 24" {...base} strokeWidth="2.5"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
  ),
  trash: (
    <svg width="16" height="16" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <polyline points="3 6 5 6 21 6" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /><path d="M10 11v6" /><path d="M14 11v6" /><path d="M9 6V4h6v2" />
    </svg>
  ),
  download: (
    <svg width="16" height="16" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" />
    </svg>
  ),
  upload: (
    <svg width="24" height="24" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="17 8 12 3 7 8" /><line x1="12" y1="3" x2="12" y2="15" />
    </svg>
  ),
  pencil: (
    <svg width="16" height="16" viewBox="0 0 24 24" {...base} strokeWidth="1.5"><path d="M12 20h9" /><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z" /></svg>
  ),
  plus: (
    <svg width="16" height="16" viewBox="0 0 24 24" {...base} strokeWidth="2"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
  ),
  eye: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" /></svg>
  ),
  admin: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5"><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z" /><polyline points="9 12 11 14 15 10" /></svg>
  ),
  users: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c.6-3.6 3.3-6 6.5-6s5.9 2.4 6.5 6" /><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8" /><path d="M18 14.4c1.9.8 3.2 2.9 3.5 5.6" />
    </svg>
  ),
  prior: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5"><line x1="3" y1="20" x2="21" y2="20" /><path d="M3 19c3 0 4-13 9-13s6 13 9 13" /></svg>
  ),
  transform: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5"><line x1="3" y1="20" x2="21" y2="20" /><line x1="3" y1="20" x2="3" y2="4" /><path d="M3 18c4-1 6-10 10-11s5-1 8-1" /></svg>
  ),
  sampler: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <rect x="6" y="6" width="12" height="12" rx="1.5" /><rect x="9.5" y="9.5" width="5" height="5" />
      <path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3" />
    </svg>
  ),
  audit: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5">
      <rect x="5" y="4" width="14" height="17" rx="1.5" /><path d="M9 4V3h6v1" /><line x1="8.5" y1="10" x2="15.5" y2="10" /><line x1="8.5" y1="14" x2="15.5" y2="14" /><line x1="8.5" y1="18" x2="12.5" y2="18" />
    </svg>
  ),
  lock: (
    <svg width="14" height="14" viewBox="0 0 24 24" {...base} strokeWidth="2"><rect x="5" y="11" width="14" height="10" rx="1.5" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
  ),
  chevronRight: (
    <svg width="14" height="14" viewBox="0 0 24 24" {...base} strokeWidth="2"><polyline points="9 18 15 12 9 6" /></svg>
  ),
  chevronDown: (
    <svg width="14" height="14" viewBox="0 0 24 24" {...base} strokeWidth="2"><polyline points="6 9 12 15 18 9" /></svg>
  ),
  eyeOff: (
    <svg width="18" height="18" viewBox="0 0 24 24" {...base} strokeWidth="1.5"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" /><line x1="1" y1="1" x2="23" y2="23" /></svg>
  ),
};
