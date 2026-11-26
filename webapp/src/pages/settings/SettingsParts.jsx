export function Row({ label, hint, htmlFor, error, children }) {
  return (
    <div className="settings-row">
      <div className="flex flex-col gap-0.5">
        <label htmlFor={htmlFor} className="text-label">{label}</label>
        {hint && <span className="text-caption text-ink-muted">{hint}</span>}
      </div>
      <div className="flex flex-col gap-1">
        {children}
        {error && <span id={`${htmlFor}-err`} role="alert" className="text-caption text-critical-text">{error}</span>}
      </div>
    </div>
  );
}

export function Section({ title, hint, note, children }) {
  return (
    <section className="card flex flex-col">
      <h2 className="m-0 text-section-title">{title}</h2>
      {hint && <p className="m-0 mb-1 mt-1 text-caption text-ink-muted">{hint}</p>}
      {note && <p role="note" className="m-0 mt-1 text-caption font-medium text-ink-secondary">{note}</p>}
      <div className="mt-2">{children}</div>
    </section>
  );
}

export const invalidProps = (id, error) => ({
  "aria-invalid": !!error || undefined,
  "aria-describedby": error ? `${id}-err` : undefined,
});
