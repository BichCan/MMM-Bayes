import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AsyncView } from "../../components/ui/AsyncState.jsx";
import { featuresApi } from "../../api/features.js";
import { enabledEventRanges } from "./eventDates.js";
import { useFocusTrap } from "../../hooks/useFocusTrap.js";

const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const pct = (r) => {
  const v = Math.round(r * 100);
  return v === 0 ? "0%" : `${v > 0 ? "+" : "−"}${Math.abs(v)}%`;
};
const DAY = 86_400_000;
const dayIndex = (a, b) => Math.round((new Date(`${b}T00:00:00Z`) - new Date(`${a}T00:00:00Z`)) / DAY);

const PREVIEW_SPIKES = 5;

const REGIME_REASONS = ["Mở thêm kênh bán", "Đổi giá / đổi sản phẩm", "Thay đổi cách ghi nhận số liệu", "Khác"];

function Chart({ data, events, onPickSpike }) {
  const { series, regimes, spikes } = data;
  const W = 1000;
  const H = 240;
  const L = 56;
  const R = 984;
  const T = 24;
  const B = 216;
  const first = series[0].date;
  const span = dayIndex(first, series[series.length - 1].date) || 1;
  const max = Math.max(...series.map((s) => s.revenue)) * 1.05;
  const x = (d) => L + (dayIndex(first, d) / span) * (R - L);
  const y = (v) => B - (Math.max(v, 0) / max) * (B - T);
  const path = series.map((s, i) => `${i ? "L" : "M"}${x(s.date).toFixed(1)} ${y(s.revenue).toFixed(1)}`).join(" ");
  const ticks = [0, 0.5, 1].map((t) => Math.round((max * t) / 100) * 100);
  const months = series.filter((s) => s.date.endsWith("-01-01") || s.date.endsWith("-07-01"));
  const last = series[series.length - 1].date;
  const ranges = enabledEventRanges(events, first, last);
  const alt = `Doanh thu theo ngày ${dmy(first)} đến ${dmy(series[series.length - 1].date)} với ${spikes.length} ngày gai${regimes.length ? " và mốc đổi chế độ A" : ""}.`;
  return (
    <svg viewBox={`0 0 ${W} ${H + 20}`} width="100%" role="img" aria-label={alt}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={L} y1={y(t)} x2={R} y2={y(t)} stroke="#d3dcd9" />
          <text x={L - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#5f6d6a">{t}</text>
        </g>
      ))}
      {months.map((m) => (
        <text key={m.date} x={x(m.date)} y={H + 14} textAnchor="middle" fontSize="11" fill="#5f6d6a">{`${m.date.slice(5, 7)}/${m.date.slice(0, 4)}`}</text>
      ))}
      {ranges.map((r) => (
        <rect key={r.key} x={x(r.start)} y={T} width={Math.max(2, x(r.end) - x(r.start))} height={B - T} fill="#0e5e5a" fillOpacity="0.12">
          <title>{`${r.name}: ${dmy(r.start)}${r.end !== r.start ? ` đến ${dmy(r.end)}` : ""}`}</title>
        </rect>
      ))}
      {regimes.map((r) => (
        <g key={r.id}>
          <rect x={x(r.start_date)} y={T} width={R - x(r.start_date)} height={B - T} fill="#fab219" fillOpacity="0.07" />
          <line x1={x(r.start_date)} y1={12} x2={x(r.start_date)} y2={B} stroke="#8a5a00" strokeWidth="1.5" strokeDasharray="4 3" />
          <text x={x(r.start_date) + 7} y={22} fontSize="12" fontWeight="600" fill="#8a5a00">{r.letter}</text>
        </g>
      ))}
      <path d={path} fill="none" stroke="#2a78d6" strokeWidth="1.5" />
      {spikes.map((s, i) => {
        const cy = y(series.find((p) => p.date === s.date)?.revenue ?? 0);
        const inEvent = !!s.calendar_event;
        const tip = inEvent ? `${dmy(s.date)}: Thuộc sự kiện ${s.calendar_event}` : `${dmy(s.date)}: Dữ liệu bình thường (không thuộc sự kiện nào). Bấm để thêm sự kiện một lần cho ngày này.`;
        const pick = () => !inEvent && onPickSpike(s.date);
        return (
          <g
            key={s.id}
            className={inEvent ? "" : "cursor-pointer"}
            role={inEvent ? undefined : "button"}
            tabIndex={inEvent ? undefined : 0}
            aria-label={tip}
            onClick={pick}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } }}
          >
            <title>{tip}</title>
            <circle cx={x(s.date)} cy={cy} r="5" fill={inEvent ? "#0e5e5a" : "#fff"} stroke={inEvent ? "#0e5e5a" : "#5f6d6a"} strokeWidth="2" />
            <text x={x(s.date)} y={cy - 10} textAnchor="middle" fontSize="11" fontWeight="600" fill="#142422">{i + 1}</text>
          </g>
        );
      })}
    </svg>
  );
}

function RegimeCard({ projectId, regime, onSaved }) {
  const saved = regime.decision;
  const [choice, setChoice] = useState(saved?.decision ?? "keep");
  const [start, setStart] = useState(saved?.start_date ?? regime.start_date);
  const [reason, setReason] = useState(saved?.reason ?? REGIME_REASONS[0]);
  const [note, setNote] = useState(saved?.note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function save() {
    setBusy(true);
    setError("");
    setDone(false);
    try {
      await featuresApi.decide({
        params: { id: projectId, aid: regime.id },
        body: choice === "keep" ? { decision: "keep" } : { decision: "regime_shift", start_date: start, reason, note },
      });
      setDone(true);
      onSaved();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const radio = (value, title, help) => (
    <label className="flex cursor-pointer items-start gap-2.5 rounded-md border border-line p-3">
      <input type="radio" name={`regime-${regime.id}`} className="mt-1 accent-brand" checked={choice === value} onChange={() => { setChoice(value); setDone(false); }} />
      <span className="flex flex-col">
        <span className="text-body font-medium">{title}</span>
        <span className="text-caption text-ink-secondary">{help}</span>
      </span>
    </label>
  );

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-warning-text bg-warning-bg/40 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-body">
          <span className="font-mono font-semibold">{regime.letter}</span>, Đổi chế độ doanh thu từ <span className="font-mono">{dmy(regime.start_date)}</span>{" "}
          <span className="text-caption text-ink-secondary">{pct(regime.yoy_pct)} so với cùng kỳ, chi tiêu QC {pct(regime.spend_pct)}</span>
        </span>
        <span className="text-caption text-ink-secondary">Cảnh báo, không chặn fit</span>
      </div>
      <fieldset className="m-0 flex flex-wrap gap-3 border-0 p-0">
        <legend className="sr-only">Cách xử lý đổi chế độ</legend>
        {radio("keep", "Giữ nguyên", "Coi là biến động bình thường. Trend linh hoạt tự hấp thụ; không thêm thành phần nào.")}
        {radio("regime_shift", "Đánh dấu là đổi chế độ", "Thêm một bậc thay đổi mức nền từ ngày đã chọn, để mô hình không gán phần tăng này cho quảng cáo.")}
      </fieldset>
      {choice === "regime_shift" && (
        <div className="flex flex-wrap gap-3">
          <div className="flex min-w-[180px] flex-col gap-1">
            <label htmlFor="rg-start" className="text-label">Ngày bắt đầu chế độ mới</label>
            <input id="rg-start" type="date" className="field font-mono" value={start} onChange={(e) => setStart(e.target.value)} />
          </div>
          <div className="flex min-w-[220px] flex-col gap-1">
            <label htmlFor="rg-reason" className="text-label">Lý do</label>
            <select id="rg-reason" className="field" value={reason} onChange={(e) => setReason(e.target.value)}>
              {REGIME_REASONS.map((r) => <option key={r}>{r}</option>)}
            </select>
          </div>
          <div className="flex min-w-[240px] flex-[1_1_240px] flex-col gap-1">
            <label htmlFor="rg-note" className="text-label">Ghi chú</label>
            <input id="rg-note" className="field" placeholder="VD: mở gian hàng trên sàn TMĐT từ 3/2025" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={save}>{busy ? "Đang lưu…" : "Lưu lựa chọn"}</button>
        {done && <span role="status" className="text-caption text-good-text">Đã lưu</span>}
        {!done && saved && <span className="text-caption text-ink-muted">Đã lưu trước đó: {saved.decision === "keep" ? "Giữ nguyên" : "Đổi chế độ"}</span>}
        {!saved && !done && <span className="text-caption text-ink-muted">Chưa lưu lựa chọn</span>}
        {error && <span role="alert" className="text-caption text-critical-text">{error}</span>}
      </div>
      <span className="text-caption text-ink-secondary">
        Nếu đây là lỗi số liệu, <Link to={`/projects/${projectId}/quality`}>sửa ở bước 2</Link> rồi chạy lại phát hiện. Lựa chọn và ghi chú được lưu vào Hoạt động và báo cáo.
      </span>
    </div>
  );
}

function SpikeRow({ index, spike, onPickSpike }) {
  return (
    <tr>
      <td className="td pl-6 font-mono">{index}</td>
      <td className="td font-mono">{dmy(spike.date)}</td>
      <td className="td font-mono">{pct(spike.uplift_pct)}</td>
      <td className="td">
        <span className="font-mono">{spike.spend_ratio.toFixed(1).replace(".", ",")}× TB</span>
        {spike.spend_high && <div className="text-caption text-warning-text">QC cao bất thường</div>}
      </td>
      <td className="td pr-6">
        {spike.calendar_event ? (
          <span className="text-data text-brand">Thuộc sự kiện {spike.calendar_event}</span>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-data text-ink-secondary">Dữ liệu bình thường (không thuộc sự kiện nào)</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onPickSpike(spike.date)}>Thêm sự kiện một lần</button>
          </div>
        )}
      </td>
    </tr>
  );
}

function SpikeTable({ spikes, onPickSpike }) {
  return (
    <table className="w-full min-w-[720px] border-collapse">
      <thead>
        <tr>
          <th className="th pl-6">#</th>
          <th className="th">Ngày</th>
          <th className="th" title="So với nền: trung vị 28 ngày quanh đó, không tính chính ngày gai.">Mức thay đổi</th>
          <th className="th">Chi tiêu QC</th>
          <th className="th pr-6">Xử lý trong mô hình</th>
        </tr>
      </thead>
      <tbody>
        {spikes.map((s) => <SpikeRow key={s.spike.id} index={s.index} spike={s.spike} onPickSpike={onPickSpike} />)}
      </tbody>
    </table>
  );
}

function SpikesDialog({ spikes, onPickSpike, onClose }) {
  const boxRef = useRef(null);
  const closeRef = useRef(null);
  useFocusTrap(boxRef, true);
  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  const covered = spikes.filter((s) => s.spike.calendar_event).length;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={boxRef} role="dialog" aria-modal="true" aria-labelledby="spikes-title" className="flex max-h-[85vh] w-full max-w-[960px] flex-col gap-3 rounded-lg border border-line bg-surface-card py-5 shadow-pop">
        <div className="flex flex-wrap items-baseline justify-between gap-2 px-6">
          <h2 id="spikes-title" className="m-0 text-section-title">Tất cả ngày gai</h2>
          <span className="text-label">{spikes.length} ngày gai, {covered} thuộc sự kiện đang bật</span>
        </div>
        <div className="min-h-0 flex-1 overflow-auto">
          <SpikeTable spikes={spikes} onPickSpike={(date) => { onClose(); onPickSpike(date); }} />
        </div>
        <div className="flex justify-end px-6">
          <button ref={closeRef} type="button" className="btn btn-secondary" onClick={onClose}>Đóng</button>
        </div>
      </div>
    </div>
  );
}

export default function SpikesSection({ projectId, query, events, onChanged, onPickSpike }) {
  const data = query.data;
  const covered = data ? data.spikes.filter((s) => s.calendar_event).length : 0;
  const [showAll, setShowAll] = useState(false);
  const closeAll = useCallback(() => setShowAll(false), []);
  return (
    <section id="spikes" className="card flex scroll-mt-4 flex-col gap-4 px-0 py-5">
      <div className="flex flex-col gap-3 px-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-col gap-0.5">
            <h2 className="m-0 text-section-title">Biến động doanh thu</h2>
            <span className="text-caption text-ink-secondary">Phát hiện trước khi fit, không dùng mô hình. Nền tô màu là ngày của sự kiện đang bật.</span>
          </div>
          {data && (
            <span className="text-label">
              {data.regimes.length} đổi chế độ, {data.spikes.length} ngày gai, {covered} thuộc sự kiện đang bật
            </span>
          )}
        </div>
        <p role="note" className="m-0 rounded-md border border-line bg-surface-page p-3 text-data">
          Ngày gai nằm trong sự kiện đang bật được mô hình tính là sự kiện; ngày gai còn lại được coi là dữ liệu bình thường. Chỉ thêm sự kiện khi biết có khuyến mãi, ra mắt sản phẩm hay sự kiện bên ngoài: nếu gai do quảng cáo gây ra, biến sự kiện sẽ lấy mất công của quảng cáo.
        </p>
      </div>

      <AsyncView query={query} errorTitle="Không tải được biến động doanh thu">
        {(d) => (
          <>
            <div className="px-6"><Chart data={d} events={events} onPickSpike={onPickSpike} /></div>
            <div className="flex flex-col gap-3 px-6">
              {d.regimes.map((r) => <RegimeCard key={`${r.id}-${r.decision?.decision}`} projectId={projectId} regime={r} onSaved={onChanged} />)}
            </div>
            {(() => {
              const numbered = d.spikes.map((spike, i) => ({ spike, index: i + 1 }));
              const shown = numbered.slice(0, PREVIEW_SPIKES);
              return (
                <>
                  {shown.length > 0 && <div className="overflow-x-auto"><SpikeTable spikes={shown} onPickSpike={onPickSpike} /></div>}
                  {numbered.length > PREVIEW_SPIKES && (
                    <div className="flex flex-wrap items-center gap-3 px-6">
                      <span className="text-caption text-ink-secondary">Đang hiện {PREVIEW_SPIKES} trên {numbered.length} ngày gai.</span>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowAll(true)}>Xem chi tiết</button>
                    </div>
                  )}
                  {showAll && <SpikesDialog spikes={numbered} onPickSpike={onPickSpike} onClose={closeAll} />}
                </>
              );
            })()}
            <p className="m-0 px-6 text-caption text-ink-muted">
              TB = chi tiêu quảng cáo trung bình 28 ngày trước đó. Bấm một chấm xám trên biểu đồ để thêm sự kiện một lần cho ngày đó.
            </p>
          </>
        )}
      </AsyncView>
    </section>
  );
}
