import { useState } from "react";
import { adminApi } from "../../../api/admin.js";
import { formatInt } from "../../../lib/format.js";
import { Field, FormDialog } from "../ui.jsx";

const MAX_ERRORS_SHOWN = 50;

function errorText(e) {
  if (typeof e === "string") return e;
  const where = e?.row ?? e?.line;
  const msg = e?.error ?? e?.message ?? JSON.stringify(e);
  return where != null ? `Dòng ${where}: ${msg}` : msg;
}

function ImportResult({ result }) {
  const errors = result.errors ?? [];
  return (
    <div className="flex flex-col gap-2">
      <div className="readout grid-cols-3">
        {[["Tạo mới", result.created], ["Cập nhật", result.updated], ["Lỗi", errors.length]].map(([label, n]) => (
          <div key={label} className="card flex flex-col gap-0.5">
            <span className="text-caption text-ink-secondary">{label}</span>
            <span className={`font-mono text-section-title ${label === "Lỗi" && n > 0 ? "text-critical-text" : ""}`}>{formatInt(n)}</span>
          </div>
        ))}
      </div>
      {errors.length > 0 && (
        <ul className="m-0 max-h-48 list-none overflow-y-auto rounded-md border border-line p-0 text-data">
          {errors.slice(0, MAX_ERRORS_SHOWN).map((e, i) => <li key={i} className="border-t border-line px-3 py-1.5 first:border-t-0">{errorText(e)}</li>)}
          {errors.length > MAX_ERRORS_SHOWN && <li className="border-t border-line px-3 py-1.5 text-ink-muted">Còn {formatInt(errors.length - MAX_ERRORS_SHOWN)} lỗi khác.</li>}
        </ul>
      )}
    </div>
  );
}

export default function ImportPriorsDialog({ open, onClose, onImported }) {
  const [file, setFile] = useState(null);
  const [fileError, setFileError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  async function submit() {
    if (result) return onClose();
    if (!file) return setFileError("Chọn tệp CSV.");
    if (!/\.csv$/i.test(file.name)) return setFileError("Tệp phải có đuôi .csv.");
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      setResult(await adminApi.priors.import({ body: form }));
      onImported();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <FormDialog open={open} title="Nhập CSV prior học được" submitLabel={result ? "Xong" : "Tải lên và nhập"} busy={busy} error={error} onSubmit={submit} onClose={onClose}
      description="Tệp đúng định dạng learned_priors_export.csv (cột industry, channel, mu_log, sd_log…). Mỗi dòng thành prior ROI học được theo ngành và kênh, phân phối LogNormal; prior đã có cùng mã sẽ được cập nhật.">
      {result ? <ImportResult result={result} /> : (
        <Field label="Tệp CSV" error={fileError}>
          {(id, describedBy) => (
            <input id={id} type="file" accept=".csv,text/csv" className="field py-2" aria-describedby={describedBy}
              onChange={(e) => { setFile(e.target.files?.[0] ?? null); setFileError(""); }} />
          )}
        </Field>
      )}
    </FormDialog>
  );
}
