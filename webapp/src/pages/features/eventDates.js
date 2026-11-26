const DAY = 86_400_000;
const fmt = (d) => d.toISOString().slice(0, 10);
const addDays = (s, n) => fmt(new Date(new Date(`${s}T00:00:00Z`).getTime() + n * DAY));

function startOf(rule, year) {
  if (rule.type === "fixed") return fmt(new Date(Date.UTC(year, rule.month - 1, rule.day)));
  if (rule.type !== "nth_weekday") return null;
  let day;
  if (rule.nth === "last") {
    const last = new Date(Date.UTC(year, rule.month, 0));
    day = last.getUTCDate() - ((last.getUTCDay() - rule.weekday + 7) % 7);
  } else {
    const first = new Date(Date.UTC(year, rule.month - 1, 1));
    day = 1 + ((rule.weekday - first.getUTCDay() + 7) % 7) + (Number(rule.nth) - 1) * 7;
  }
  return addDays(fmt(new Date(Date.UTC(year, rule.month - 1, day))), rule.offset_days ?? 0);
}

export function enabledEventRanges(events, from, to) {
  const out = [];
  const years = [];
  for (let y = Number(from.slice(0, 4)) - 1; y <= Number(to.slice(0, 4)); y++) years.push(y);
  for (const ev of events ?? []) {
    if (!ev.enabled || !ev.rule) continue;
    const dur = Math.max(1, Number(ev.rule.duration_days) || 1);
    const starts = ev.rule.type === "once" ? [ev.rule.start_date] : years.map((y) => startOf(ev.rule, y));
    for (const s of starts) {
      if (!s) continue;
      const e = addDays(s, dur - 1);
      if (e < from || s > to) continue;
      out.push({ key: `${ev.id}-${s}`, name: ev.name, start: s < from ? from : s, end: e > to ? to : e });
    }
  }
  return out;
}
