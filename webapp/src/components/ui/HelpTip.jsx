import { useId, useState } from "react";

export default function HelpTip({ text, label }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className="relative inline-flex">
      <button
        type="button"
        aria-label={label ? `Giải thích: ${label}` : "Giải thích"}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        className="inline-flex h-5 w-5 cursor-help items-center justify-center rounded-full border border-line-strong bg-transparent p-0 text-tiny text-ink-secondary hover:bg-surface-sunken hover:text-ink"
        onClick={() => setOpen(true)}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
      >
        ?
      </button>
      {open && (
        <span id={id} role="tooltip" className="absolute left-0 top-full z-20 mt-1 w-64 max-w-[80vw] rounded-md border border-line bg-surface-card px-3 py-2 text-left text-caption font-normal text-ink shadow-pop">
          {text}
        </span>
      )}
    </span>
  );
}
