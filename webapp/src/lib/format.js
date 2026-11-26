const rtf = new Intl.RelativeTimeFormat("vi", { numeric: "auto" });

const LOCALES = { vi: "vi-VN", en: "en-US" };
let numberLocale = LOCALES.vi;

export function setNumberFormat(code) {
  numberLocale = LOCALES[code] ?? LOCALES.vi;
}

export function formatNumber(n, { min = 0, max = min } = {}) {
  return typeof n === "number" && Number.isFinite(n) ? n.toLocaleString(numberLocale, { minimumFractionDigits: min, maximumFractionDigits: max }) : "—";
}

export function relativeTime(iso) {
  if (!iso) return "—";
  const diff = (new Date(iso).getTime() - Date.now()) / 1000;
  const abs = Math.abs(diff);
  if (abs < 60) return "vừa xong";
  if (abs < 3600) return rtf.format(Math.round(diff / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), "hour");
  if (abs < 86400 * 30) return rtf.format(Math.round(diff / 86400), "day");
  return formatDate(iso);
}

export function formatDate(iso) {
  return iso ? new Date(iso).toLocaleDateString("vi-VN") : "—";
}

export function formatTime(iso) {
  return new Date(iso).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

export function formatBytes(n) {
  if (n == null) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 ** 2).toFixed(1).replace(".", ",")} MB`;
}

export function formatInt(n) {
  return n == null ? "—" : n.toLocaleString(numberLocale);
}

export function formatMonthRange(from, to) {
  if (!from || !to) return "—";
  const m = (s) => `${s.slice(5, 7)}/${s.slice(0, 4)}`;
  return `${m(from)} – ${m(to)}`;
}

export function dayLabel(iso) {
  const d = new Date(iso);
  const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((start(new Date()) - start(d)) / 86_400_000);
  if (days === 0) return "Hôm nay";
  if (days === 1) return "Hôm qua";
  return d.toLocaleDateString("vi-VN");
}

export function formatDuration(sec) {
  if (sec == null) return "—";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

export function formatDateTime(iso) {
  return iso ? new Date(iso).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" }) : "—";
}

export function formatAmount(n) {
  return n == null || Number.isNaN(n) ? "" : n.toLocaleString(numberLocale, { maximumFractionDigits: 2 });
}

export function parseAmount(text) {
  let s = String(text ?? "").replace(/\s/g, "");
  if (numberLocale === LOCALES.en && /^\d{1,3}(,\d{3})+(\.\d+)?$/.test(s)) s = s.replace(/,/g, "#").replace(".", ",").replace(/#/g, ".");
  if (/^\d+$/.test(s)) return Number(s);
  if (/^\d{1,3}(\.\d{3})+(,\d+)?$/.test(s)) return Number(s.replace(/\./g, "").replace(",", "."));
  if (/^\d+,\d+$/.test(s)) return Number(s.replace(",", "."));
  if (/^\d+\.\d+$/.test(s)) return Number(s);
  return NaN;
}
