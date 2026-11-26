import { useEffect, useRef, useState } from "react";
import { AsyncView } from "../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../components/ui/ConfirmDialog.jsx";
import { featuresApi } from "../../api/features.js";
const WEEKDAYS = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];

const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const DEFAULT_RULE = { type: "nth_weekday", weekday: 4, nth: 4, month: 11, offset_days: 0, duration_days: 1 };
const today = () => new Date().toISOString().slice(0, 10);
export const onceRule = (date) => ({ type: "once", start_date: date, duration_days: 1 });

function RuleFields({ rule, onChange, idp }) {
  const set = (patch) => onChange({ ...rule, ...patch });
  const numInput = (key, label, min, max) => (
    <div className="flex min-w-[120px] flex-col gap-1">
      <label className="text-label" htmlFor={`${idp}-${key}`}>{label}</label>
      <input id={`${idp}-${key}`} type="number" min={min} max={max} className="field font-mono" value={rule[key] ?? ""} onChange={(e) => set({ [key]: e.target.value === "" ? "" : Number(e.target.value) })} />
    </div>
  );
  const select = (key, label, options, parse = Number) => (
    <div className="flex min-w-[120px] flex-col gap-1">
      <label className="text-label" htmlFor={`${idp}-${key}`}>{label}</label>
      <select id={`${idp}-${key}`} className="field" value={rule[key]} onChange={(e) => set({ [key]: parse(e.target.value) })}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </div>
  );
  const months = Array.from({ length: 12 }, (_, i) => [i + 1, String(i + 1)]);
  const once = rule.type === "once";
  return (
    <>
      <fieldset className="m-0 flex flex-wrap gap-x-5 gap-y-1 border-0 p-0">
        <legend className="pb-1 text-label">Kiểu sự kiện</legend>
        {[[false, "Lặp hằng năm"], [true, "Một lần"]].map(([v, l]) => (
          <label key={l} className="flex items-center gap-2 text-body">
            <input type="radio" name={`${idp}-kind`} className="accent-brand" checked={once === v} onChange={() => onChange(v ? onceRule(today()) : { ...DEFAULT_RULE })} />
            {l}
          </label>
        ))}
      </fieldset>
      {once ? (
        <div className="flex flex-wrap gap-3">
          <div className="flex min-w-[180px] flex-col gap-1">
            <label className="text-label" htmlFor={`${idp}-start`}>Ngày bắt đầu</label>
            <input id={`${idp}-start`} type="date" className="field font-mono" value={rule.start_date ?? ""} onChange={(e) => set({ start_date: e.target.value })} />
          </div>
          {numInput("duration_days", "Số ngày", 1, 30)}
        </div>
      ) : (
        <>
      <fieldset className="m-0 flex flex-wrap gap-x-5 gap-y-1 border-0 p-0">
        <legend className="pb-1 text-label">Cách xác định ngày</legend>
        {[["fixed", "Ngày cố định"], ["nth_weekday", "Theo thứ trong tháng"], ["lunar", "Âm lịch"]].map(([v, l]) => (
          <label key={v} className="flex items-center gap-2 text-body">
            <input type="radio" name={`${idp}-type`} className="accent-brand" checked={rule.type === v} onChange={() => onChange(v === "nth_weekday" ? { ...DEFAULT_RULE } : { type: v, day: 1, month: 1, duration_days: 1 })} />
            {l}
          </label>
        ))}
      </fieldset>
      <div className="flex flex-wrap gap-3">
        {rule.type === "nth_weekday" ? (
          <>
            {select("weekday", "Thứ", WEEKDAYS.map((w, i) => [i, w]))}
            {select("nth", "Lần thứ", [[1, "1"], [2, "2"], [3, "3"], [4, "4"], [5, "5"], ["last", "Cuối"]], (v) => (v === "last" ? "last" : Number(v)))}
            {select("month", "Tháng", months)}
            {numInput("offset_days", "Lệch so với ngày đó (ngày)", -30, 30)}
          </>
        ) : (
          <>
            {numInput("day", "Ngày", 1, 31)}
            {select("month", "Tháng", months)}
          </>
        )}
        {numInput("duration_days", "Kéo dài (ngày)", 1, 30)}
      </div>
        </>
      )}
    </>
  );
}

function Preview({ projectId, rule }) {
  const [state, setState] = useState(null);
  useEffect(() => {
    const t = setTimeout(() => {
      featuresApi.events
        .preview({ params: { id: projectId }, body: { rule } })
        .then((r) => setState(r))
        .catch((e) => setState({ error: e.message }));
    }, 300);
    return () => clearTimeout(t);
  }, [projectId, JSON.stringify(rule)]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!state) return <span className="text-caption text-ink-muted">Đang tính ngày…</span>;
  if (state.error) return <span className="text-caption text-critical-text">{state.error}</span>;
  if (state.note) return <span className="text-caption text-ink-muted">{state.note}</span>;
  return (
    <span className="text-caption text-ink-secondary">
      Xem trước: {state.years.map((y) => `${dmy(y.dates[0])}${y.dates.length > 1 ? `–${dmy(y.dates[y.dates.length - 1])}` : ""}`).join(", ")}
    </span>
  );
}

function EventForm({ projectId, initial, initialRule, title, submitLabel, onSubmit, onCancel }) {
  const [name, setName] = useState(initial?.name ?? "");
  const [rule, setRule] = useState(initial?.rule ?? initialRule ?? DEFAULT_RULE);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const idp = initial?.id ?? "new";

  async function submit() {
    setBusy(true);
    setError("");
    try {
      await onSubmit({ name, rule });
      if (!initial) {
        setName("");
        setRule(DEFAULT_RULE);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-md border-[1.5px] border-dashed border-line-strong bg-[#fbfbf9] p-4">
      <span className="text-body font-medium">{title ?? (initial ? `Sửa “${initial.name}”` : "Thêm sự kiện")}</span>
      <div className="flex max-w-[420px] flex-col gap-1">
        <label htmlFor={`${idp}-name`} className="text-label">Tên</label>
        <input id={`${idp}-name`} className="field" placeholder="VD: Tết Nguyên đán" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <RuleFields rule={rule} onChange={setRule} idp={idp} />
      <Preview projectId={projectId} rule={rule} />
      {error && <span role="alert" className="text-caption text-critical-text">{error}</span>}
      <div className="flex justify-end gap-2">
        {onCancel && <button type="button" className="btn btn-secondary btn-sm" onClick={onCancel}>Hủy</button>}
        <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={submit}>{submitLabel}</button>
      </div>
    </div>
  );
}

export default function CalendarSection({ projectId, query, onChanged, prefill, onPrefillDone }) {
  const prefillRef = useRef(null);
  useEffect(() => {
    if (prefill) prefillRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [prefill]);
  const [editing, setEditing] = useState(null);
  const [toDelete, setToDelete] = useState(null);
  const [deleteError, setDeleteError] = useState("");
  const [error, setError] = useState("");
  const params = { id: projectId };

  async function act(fn) {
    setError("");
    try {
      await fn();
      onChanged();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section id="events" className="card flex scroll-mt-4 flex-col gap-4 px-6 py-5">
      <div className="flex flex-col gap-0.5">
        <h2 className="m-0 text-section-title">Sự kiện</h2>
        <span className="text-caption text-ink-secondary">Lặp hằng năm hoặc một lần. Mỗi sự kiện đang bật thành một cờ trong mô hình. Sự kiện cho giai đoạn tương lai khai báo ở bước 6.</span>
      </div>
      {error && <p role="alert" className="m-0 text-data text-critical-text">{error}</p>}
      <AsyncView query={query} errorTitle="Không tải được sự kiện">
        {(events) => (
          <div className="flex flex-col gap-3">
            {events.length === 0 && (
              <p className="m-0 text-caption text-ink-secondary">Chưa có sự kiện nào. Mô hình sẽ huấn luyện không có cờ sự kiện lịch.</p>
            )}
            {events.length > 0 && !events.some((ev) => ev.enabled) && (
              <p role="note" className="m-0 rounded-md border border-line bg-surface-page p-3 text-data">
                Các sự kiện dưới đây là gợi ý và đang tắt. Bật sự kiện mà doanh nghiệp bạn có tham gia; sự kiện tắt không được đưa vào mô hình.
              </p>
            )}
            {events.map((ev) =>
              editing === ev.id ? (
                <EventForm
                  key={ev.id}
                  projectId={projectId}
                  initial={ev}
                  submitLabel="Lưu sự kiện"
                  onCancel={() => setEditing(null)}
                  onSubmit={async (v) => {
                    await featuresApi.events.update({ params: { ...params, eid: ev.id }, body: v });
                    setEditing(null);
                    onChanged();
                  }}
                />
              ) : (
                <div key={ev.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-line px-4 py-3">
                  <label className="flex min-w-[260px] flex-[1_1_320px] cursor-pointer items-start gap-2.5">
                    <input type="checkbox" className="mt-1 h-4 w-4 accent-brand" checked={ev.enabled} onChange={(e) => act(() => featuresApi.events.update({ params: { ...params, eid: ev.id }, body: { enabled: e.target.checked } }))} />
                    <span className="flex flex-col">
                      <span className="text-body font-medium">{ev.name}</span>
                      <span className="text-caption text-ink-secondary">{ev.builtin ? "Có sẵn" : "Bạn thêm"}, {ev.description}</span>
                    </span>
                  </label>
                  <span className="flex gap-2">
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => setEditing(ev.id)}>Sửa</button>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setDeleteError(""); setToDelete(ev); }}>Xóa</button>
                  </span>
                </div>
              ),
            )}
            {prefill && (
              <div ref={prefillRef}>
                <EventForm
                  key={prefill.nonce}
                  projectId={projectId}
                  initialRule={onceRule(prefill.date)}
                  title={`Thêm sự kiện một lần (${dmy(prefill.date)})`}
                  submitLabel="Thêm sự kiện"
                  onCancel={onPrefillDone}
                  onSubmit={async (v) => {
                    await featuresApi.events.create({ params, body: v });
                    onPrefillDone();
                    onChanged();
                  }}
                />
              </div>
            )}
            <EventForm
              projectId={projectId}
              submitLabel="Thêm sự kiện"
              onSubmit={async (v) => {
                await featuresApi.events.create({ params, body: v });
                onChanged();
              }}
            />
          </div>
        )}
      </AsyncView>
      <ConfirmDialog
        open={!!toDelete}
        title="Xóa sự kiện lịch?"
        error={deleteError}
        confirmLabel="Xóa sự kiện"
        onCancel={() => setToDelete(null)}
        onConfirm={async () => {
          try {
            await featuresApi.events.remove({ params: { ...params, eid: toDelete.id } });
            setToDelete(null);
            onChanged();
          } catch (err) {
            setDeleteError(err.message);
          }
        }}
      >
        Sự kiện <strong className="font-semibold text-ink">{toDelete?.name}</strong> sẽ bị xóa khỏi lịch của dự án này.
      </ConfirmDialog>
    </section>
  );
}
