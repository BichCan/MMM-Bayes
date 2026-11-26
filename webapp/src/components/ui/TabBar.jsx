import { useRef } from "react";

export default function TabBar({ label, tabs, value, onChange, badge }) {
  const refs = useRef({});
  function onKeyDown(e, i) {
    const last = tabs.length - 1;
    const to = { ArrowRight: i === last ? 0 : i + 1, ArrowLeft: i === 0 ? last : i - 1, Home: 0, End: last }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    onChange(tabs[to][0]);
    refs.current[tabs[to][0]]?.focus();
  }
  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap gap-1 border-b border-line">
      {tabs.map(([id, text], i) => (
        <button
          key={id}
          ref={(el) => { refs.current[id] = el; }}
          type="button"
          role="tab"
          id={`tab-${id}`}
          aria-selected={value === id}
          aria-controls={`panel-${id}`}
          tabIndex={value === id ? 0 : -1}
          className={`-mb-px border-0 border-b-2 bg-transparent px-4 py-2.5 text-label ${value === id ? "border-brand font-semibold text-brand" : "border-transparent text-ink-secondary hover:text-ink"}`}
          onClick={() => onChange(id)}
          onKeyDown={(e) => onKeyDown(e, i)}
        >
          {text}
          {badge?.(id)}
        </button>
      ))}
    </div>
  );
}
