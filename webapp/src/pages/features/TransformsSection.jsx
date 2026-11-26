import { Fragment, useEffect, useState } from "react";
import { AsyncView } from "../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../components/ui/ConfirmDialog.jsx";
import { featuresApi } from "../../api/features.js";
import { SERIES_COLORS } from "../upload/MappingTable.jsx";

const fmt = (n) => String(n).replace(".", ",");
const num = (s) => Number(String(s).replace(",", "."));
const PRIOR_SOURCES = ["learned", "default", "manual"];
const samePrior = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const FALLBACK_OPTIONS = {
  adstock: [{ code: "geometric", name: "Geometric" }, { code: "weibull", name: "Weibull" }],
  saturation: [{ code: "hill", name: "Hill" }, { code: "logistic", name: "Logistic" }],
};

function readTransforms(data) {
  const rows = Array.isArray(data) ? data : (data?.channels ?? data?.items ?? []);
  const raw = Array.isArray(data) ? rows[0]?.transform_options : data?.transform_options;
  const pick = (kind) => (Array.isArray(raw?.[kind]) && raw[kind].length ? raw[kind] : FALLBACK_OPTIONS[kind]);
  return { rows, options: { adstock: pick("adstock"), saturation: pick("saturation") } };
}

const ENGINE_NAMES = Object.fromEntries([...FALLBACK_OPTIONS.adstock, ...FALLBACK_OPTIONS.saturation].map((o) => [o.code, o.name]));

function FunctionOptions({ options, value }) {
  const known = options.some((o) => o.code === value);
  return (
    <>
      {options.map((o) => <option key={o.code} value={o.code}>{o.name}</option>)}
      {!known && value && <option value={value}>{ENGINE_NAMES[value] ?? value} (đã tắt)</option>}
    </>
  );
}

function priorLabel(row, saved) {
  const p = row.roi_prior;
  const options = row.prior_options ?? {};
  if (saved && samePrior(p, saved.roi_prior) && saved.resolved_prior?.label) return saved.resolved_prior.label;
  if (p.source === "manual") return `Tự nhập: ${fmt(p.median)} (${fmt(p.hdi_low)} – ${fmt(p.hdi_high)})`;
  if (p.source === "default") return options.default?.label ?? "Mặc định";
  return options.learned?.label ?? options.default?.label ?? "Mặc định";
}

const CURVE_STYLE = {
  manual: { stroke: "#2a78d6", width: 2, dash: undefined },
  reference: { stroke: "#43524f", width: 1.5, dash: "4 3" },
};
const LOG_TICKS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500];
const LINEAR_STEPS = [0.5, 1, 2, 5, 10, 20, 50, 100];

function axisTicks(scale, xMin, xMax) {
  if (scale === "log") return LOG_TICKS.filter((t) => t >= xMin && t <= xMax);
  const step = LINEAR_STEPS.find((st) => xMax / st <= 6) ?? LINEAR_STEPS[LINEAR_STEPS.length - 1];
  return Array.from({ length: Math.floor(xMax / step) + 1 }, (_, i) => i * step);
}

function Curves({ preview, scale, width = 280, height = 132 }) {
  if (!preview?.view) return <span className="text-caption text-ink-muted">Đang tính phân phối…</span>;
  const axis = preview.view[scale];
  const summary = preview.view.summary;
  const keys = ["reference", "manual"].filter((k) => axis.curves[k]);
  const yMax = Math.max(...keys.flatMap((k) => axis.curves[k].map((p) => p.y))) || 1;
  const left = 10;
  const right = width - 10;
  const base = 88;
  const toUnit = scale === "log"
    ? (v) => (Math.log(v) - Math.log(axis.x_min)) / (Math.log(axis.x_max) - Math.log(axis.x_min))
    : (v) => (v - axis.x_min) / (axis.x_max - axis.x_min);
  const x = (v) => left + Math.min(Math.max(toUnit(v), 0), 1) * (right - left);
  const y = (v) => base - (v / yMax) * 76;
  const path = (pts) => pts.map((p, i) => `${i ? "L" : "M"}${x(p.x).toFixed(1)} ${y(p.y).toFixed(1)}`).join(" ");
  const heightAt = (pts, v) => pts.reduce((best, p) => (Math.abs(p.x - v) < Math.abs(best.x - v) ? p : best), pts[0]).y;
  const manual = axis.curves.manual;
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img" aria-label={`Phân phối prior ROI trên trục ${scale === "log" ? "log" : "thường"}: đường liền là tự nhập, đường đứt là prior tham chiếu; vạch dọc là trung vị, dải dưới trục là khoảng HDI 94%`}>
      <line x1={left} y1={base} x2={right} y2={base} stroke="#b4c0bc" />
      {manual && <path d={`${path(manual)} L${x(manual[manual.length - 1].x)} ${base} L${x(manual[0].x)} ${base} Z`} fill="#2a78d6" fillOpacity="0.14" stroke="none" />}
      {keys.map((k) => {
        const st = CURVE_STYLE[k];
        const sm = summary[k];
        const bandY = base + (k === "manual" ? 6 : 12);
        return (
          <g key={k}>
            <path d={path(axis.curves[k])} fill="none" stroke={st.stroke} strokeWidth={st.width} strokeDasharray={st.dash} />
            {sm && (
              <>
                <line x1={x(sm.median)} x2={x(sm.median)} y1={base} y2={y(heightAt(axis.curves[k], sm.median))} stroke={st.stroke} strokeWidth="1" strokeDasharray="2 2" />
                <line x1={x(sm.hdi_low)} x2={x(sm.hdi_high)} y1={bandY} y2={bandY} stroke={st.stroke} strokeWidth="3" strokeOpacity="0.55" strokeLinecap="round" />
                <circle cx={x(sm.median)} cy={bandY} r="2.5" fill={st.stroke} />
              </>
            )}
          </g>
        );
      })}
      {axisTicks(scale, axis.x_min, axis.x_max).map((t) => (
        <text key={t} x={x(t)} y={height - 3} textAnchor="middle" fontSize="9" fill="#5f6d6a">{fmt(t)}</text>
      ))}
    </svg>
  );
}

function CurvesLegend({ preview }) {
  const summary = preview?.view?.summary;
  if (!summary) return null;
  const band = (sm) => `trung vị ${fmt(+sm.median.toFixed(2))}, HDI 94% ${fmt(+sm.hdi_low.toFixed(2))} – ${fmt(+sm.hdi_high.toFixed(2))}`;
  return (
    <ul className="m-0 flex list-none flex-col gap-1 p-0 text-caption text-ink-secondary">
      {summary.manual && (
        <li className="flex items-start gap-2">
          <svg aria-hidden="true" width="18" height="8" className="mt-1.5 shrink-0"><line x1="0" y1="4" x2="18" y2="4" stroke={CURVE_STYLE.manual.stroke} strokeWidth="2" /></svg>
          <span>Tự nhập: {band(summary.manual)}</span>
        </li>
      )}
      {summary.reference && (
        <li className="flex items-start gap-2">
          <svg aria-hidden="true" width="18" height="8" className="mt-1.5 shrink-0"><line x1="0" y1="4" x2="18" y2="4" stroke={CURVE_STYLE.reference.stroke} strokeWidth="1.5" strokeDasharray="4 3" /></svg>
          <span className="min-w-0 break-words">{preview.reference_label ?? "Prior tham chiếu"}</span>
        </li>
      )}
    </ul>
  );
}

function ScaleToggle({ value, onChange }) {
  const opt = (id, text) => (
    <button type="button" aria-pressed={value === id} className={`btn btn-sm ${value === id ? "btn-primary" : "btn-secondary"}`} onClick={() => onChange(id)}>{text}</button>
  );
  return (
    <div role="group" aria-label="Thang trục ROI" className="flex gap-1">
      {opt("linear", "Trục thường")}
      {opt("log", "Trục log")}
    </div>
  );
}

function PriorPanel({ projectId, row, onApply, onCancel }) {
  const options = row.prior_options ?? {};
  const cur = row.roi_prior;
  const [source, setSource] = useState(() => {
    const initial = PRIOR_SOURCES.includes(cur.source) ? cur.source : "learned";
    return initial === "learned" && !options.learned ? "default" : initial;
  });
  const hasLearned = !!options.learned;
  const learnedHelp = hasLearned
    ? options.learned.label
    : `Không dùng được: ${options.learned_unavailable_reason ?? "chưa có prior học được cho kênh này."} Kênh này dùng prior mặc định.`;
  const [m, setM] = useState(fmt(cur.median ?? 2.5));
  const [lo, setLo] = useState(fmt(cur.hdi_low ?? 1));
  const [hi, setHi] = useState(fmt(cur.hdi_high ?? 5));
  const [preview, setPreview] = useState(null);
  const [scale, setScale] = useState("linear");
  const [error, setError] = useState("");

  useEffect(() => {
    if (source !== "manual") return undefined;
    const t = setTimeout(() => {
      featuresApi.transforms
        .priorPreview({ params: { id: projectId }, body: { median: num(m), hdi_low: num(lo), hdi_high: num(hi), channel_id: row.channel.id } })
        .then((r) => { setPreview(r); setError(""); })
        .catch((e) => { setPreview(null); setError(e.message); });
    }, 300);
    return () => clearTimeout(t);
  }, [projectId, row.channel.id, source, m, lo, hi]);

  const radio = (value, title, help, disabled = false) => (
    <label className={`flex items-start gap-2.5 ${disabled ? "cursor-not-allowed" : "cursor-pointer"}`}>
      <input type="radio" name={`src-${row.channel.id}`} className="mt-1 accent-brand" checked={source === value} disabled={disabled} onChange={() => setSource(value)} />
      <span className="flex min-w-0 flex-col"><span className={`text-body font-medium ${disabled ? "text-ink-muted" : ""}`}>{title}</span><span className="whitespace-normal break-words text-caption text-ink-secondary">{help}</span></span>
    </label>
  );

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-surface-page p-4">
      <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
        <legend className="pb-1 text-label">Nguồn prior ROI, {row.channel.name}</legend>
        {radio("learned", hasLearned ? "Học được từ dữ liệu ngành (khuyến nghị)" : "Học được từ dữ liệu ngành", learnedHelp, !hasLearned)}
        {radio("default", "Prior mặc định", options.default?.label ?? "")}
        {radio("manual", "Tự nhập", "Khi bạn có bằng chứng riêng, VD kết quả thử nghiệm tăng trưởng (lift test)")}
      </fieldset>
      {source === "manual" && (
        <div className="flex flex-wrap items-start gap-4">
          <div className="flex min-w-[260px] flex-[1_1_320px] flex-col gap-3">
            <div className="flex max-w-[260px] flex-col gap-1">
              <label htmlFor="pm" className="text-label">ROI bạn cho là hợp lý nhất (trung vị)</label>
              <input id="pm" inputMode="decimal" className="field font-mono" value={m} onChange={(e) => setM(e.target.value)} />
            </div>
            <div className="flex flex-col gap-1">
              <span className="text-label">ROI gần như chắc chắn nằm trong khoảng (94%)</span>
              <div className="flex items-center gap-2">
                <input aria-label="Cận dưới" inputMode="decimal" className="field w-24 font-mono" value={lo} onChange={(e) => setLo(e.target.value)} />
                <span className="text-caption">đến</span>
                <input aria-label="Cận trên" inputMode="decimal" className="field w-24 font-mono" value={hi} onChange={(e) => setHi(e.target.value)} />
              </div>
            </div>
            <span className="text-caption text-ink-muted">Hệ thống tự chuyển thành phân phối LogNormal; không cần chọn hàm phân phối.</span>
            {error && <span role="alert" className="text-caption text-critical-text">{error}</span>}
          </div>
          <div className="flex min-w-[240px] flex-[1_1_260px] flex-col gap-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-label">Xem trước</span>
              <ScaleToggle value={scale} onChange={setScale} />
            </div>
            <Curves preview={preview} scale={scale} />
            <CurvesLegend preview={preview} />
          </div>
        </div>
      )}
      <div className="flex justify-end gap-2">
        <button type="button" className="btn btn-secondary btn-sm" onClick={onCancel}>Hủy</button>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={source === "manual" && (!!error || !preview)}
          onClick={() => onApply(source === "manual" ? { source, median: num(m), hdi_low: num(lo), hdi_high: num(hi) } : { source })}
        >
          Dùng prior này
        </button>
      </div>
    </div>
  );
}

function Shapes({ row }) {
  const lag = Math.max(2, Math.min(Math.round(Number(row.max_lag)) || 28, 60));
  const bars = Array.from({ length: lag }, (_, k) => {
    if (row.adstock === "geometric") return Math.pow(0.55, k);
    const peak = Math.max(1, Math.round(lag / 4));
    return Math.exp(-((k - peak) ** 2) / (2 * (lag / 3.5) ** 2));
  });
  const top = Math.max(...bars);
  const bw = 216 / bars.length;
  const sat = (xv) => (row.saturation === "hill" ? xv ** 2 / (xv ** 2 + 0.35 ** 2) : 1 - Math.exp(-3 * xv));
  const curve = Array.from({ length: 25 }, (_, i) => `${i ? "L" : "M"}${8 + (i / 24) * 224} ${78 - sat(i / 24) * 64}`).join(" ");
  return (
    <aside aria-label={`Minh hoạ dạng hàm của ${row.channel.name}`} className="flex min-w-[240px] flex-[1_1_240px] flex-col gap-3 rounded-md border border-line p-4">
      <span className="text-label">{row.channel.name}, dạng hàm</span>
      <div className="flex flex-col gap-1">
        <span className="text-caption text-ink-secondary">Adstock: tác động theo ngày sau khi chi</span>
        <svg viewBox="0 0 240 90" width="100%" role="img" aria-label={row.adstock === "geometric" ? "Tác động giảm dần qua các ngày sau khi chi" : "Tác động đạt đỉnh sau vài ngày rồi giảm"}>
          <line x1="8" y1="78" x2="232" y2="78" stroke="#b4c0bc" />
          {bars.map((b, i) => <rect key={i} x={12 + i * bw} y={78 - (b / top) * 64} width={Math.max(bw - 4, bw * 0.6)} height={(b / top) * 64} rx={bw < 8 ? 1 : 2} fill="#2a78d6" />)}
          <text x="12" y="89" fontSize="9" fill="#5f6d6a">ngày 0</text>
          <text x="232" y="89" fontSize="9" textAnchor="end" fill="#5f6d6a">ngày {lag - 1}</text>
        </svg>
      </div>
      <div className="flex flex-col gap-1">
        <span className="text-caption text-ink-secondary">Bão hòa: doanh thu tăng thêm theo mức chi</span>
        <svg viewBox="0 0 240 90" width="100%" role="img" aria-label="Đường cong bão hòa">
          <line x1="8" y1="78" x2="232" y2="78" stroke="#b4c0bc" />
          <line x1="8" y1="8" x2="8" y2="78" stroke="#b4c0bc" />
          <path d={curve} fill="none" stroke="#2a78d6" strokeWidth="2" />
          <text x="232" y="89" fontSize="9" textAnchor="end" fill="#5f6d6a">chi tiêu →</text>
        </svg>
      </div>
      <span className="text-caption text-ink-muted">Hình dạng minh hoạ; tham số thật được ước lượng khi fit.</span>
    </aside>
  );
}

function TransformsTable({ projectId, rows: initial, options, onChanged, onDirtyChange }) {
  const [rows, setRows] = useState(initial);
  const [open, setOpen] = useState(null);
  const [selected, setSelected] = useState(initial[0]?.channel.id);
  const [busy, setBusy] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [msg, setMsg] = useState({ type: "", text: "" });

  const key = JSON.stringify(initial.map((r) => [r.channel.id, r.adstock, r.max_lag, r.saturation, r.roi_prior]));
  useEffect(() => { setRows(initial); }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  const dirty = JSON.stringify(rows.map((r) => [r.adstock, r.max_lag, r.saturation, r.roi_prior])) !== JSON.stringify(initial.map((r) => [r.adstock, r.max_lag, r.saturation, r.roi_prior]));
  const lagBad = rows.some((r) => !(Number.isInteger(Number(r.max_lag)) && Number(r.max_lag) >= 1 && Number(r.max_lag) <= 60));
  useEffect(() => { onDirtyChange?.(dirty); return () => onDirtyChange?.(false); }, [dirty]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (id, patch) => { setMsg({ type: "", text: "" }); setRows((rs) => rs.map((r) => (r.channel.id === id ? { ...r, ...patch } : r))); };
  const sel = rows.find((r) => r.channel.id === selected) ?? rows[0];

  async function save() {
    setBusy(true);
    setMsg({ type: "", text: "" });
    try {
      await featuresApi.transforms.put({
        params: { id: projectId },
        body: { channels: rows.map((r) => ({ channel_id: r.channel.id, adstock: r.adstock, max_lag: Number(r.max_lag), saturation: r.saturation, roi_prior: r.roi_prior })) },
      });
      setMsg({ type: "ok", text: "Đã lưu cấu hình" });
      onChanged();
    } catch (err) {
      setMsg({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    setConfirmReset(false);
    setBusy(true);
    try {
      await featuresApi.transforms.reset({ params: { id: projectId } });
      setOpen(null);
      onChanged();
    } catch (err) {
      setMsg({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  const priorText = (r) => priorLabel(r, initial.find((x) => x.channel.id === r.channel.id));
  const resetDialog = (
    <ConfirmDialog open={confirmReset} title="Khôi phục cấu hình mặc định?" confirmLabel="Khôi phục mặc định" cancelLabel="Giữ cấu hình" onConfirm={reset} onCancel={() => setConfirmReset(false)}>
      Mọi lựa chọn adstock, bão hòa và prior bạn đã đặt cho dự án này sẽ bị bỏ.
    </ConfirmDialog>
  );

  return (
    <>
      <div className="flex flex-wrap items-start gap-4">
        <div className="min-w-0 flex-[999_1_560px] overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse">
            <thead>
              <tr>
                <th className="th pl-2">Kênh</th>
                <th className="th" title="Geometric: giảm dần ngay từ ngày chi. Weibull: có thể đạt đỉnh sau vài ngày rồi mới giảm.">Dạng adstock</th>
                <th className="th">Lag tối đa (ngày)</th>
                <th className="th">Dạng bão hòa</th>
                <th className="th">Prior ROI</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <Fragment key={r.channel.id}>
                  <tr className={selected === r.channel.id ? "bg-brand-tint/30" : ""} onClick={() => setSelected(r.channel.id)}>
                    <td className="td pl-2">
                      <span aria-hidden="true" className="mr-2 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: SERIES_COLORS[i % SERIES_COLORS.length] }} />
                      <button type="button" className="cursor-pointer border-0 bg-transparent p-0 text-left text-body text-ink hover:underline" aria-pressed={selected === r.channel.id} aria-label={`Xem đường cong của ${r.channel.name}`} onClick={(e) => { e.stopPropagation(); setSelected(r.channel.id); }}>
                        {r.channel.name}
                      </button>
                      {r.channel.group && <span className="ml-1 text-caption text-ink-muted">(cột gộp)</span>}
                    </td>
                    <td className="td">
                      <label className="sr-only" htmlFor={`ad-${r.channel.id}`}>Adstock {r.channel.name}</label>
                      <select id={`ad-${r.channel.id}`} className="field" value={r.adstock} onChange={(e) => set(r.channel.id, { adstock: e.target.value })}>
                        <FunctionOptions options={options.adstock} value={r.adstock} />
                      </select>
                    </td>
                    <td className="td">
                      <label className="sr-only" htmlFor={`lag-${r.channel.id}`}>Lag {r.channel.name}</label>
                      <input id={`lag-${r.channel.id}`} type="number" min="1" max="60" className="field w-24 font-mono" value={r.max_lag} aria-invalid={!(Number(r.max_lag) >= 1 && Number(r.max_lag) <= 60) || undefined} onChange={(e) => set(r.channel.id, { max_lag: e.target.value })} />
                    </td>
                    <td className="td">
                      <label className="sr-only" htmlFor={`sat-${r.channel.id}`}>Bão hòa {r.channel.name}</label>
                      <select id={`sat-${r.channel.id}`} className="field" value={r.saturation} onChange={(e) => set(r.channel.id, { saturation: e.target.value })}>
                        <FunctionOptions options={options.saturation} value={r.saturation} />
                      </select>
                    </td>
                    <td className="td min-w-[220px] max-w-[360px] whitespace-normal">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="min-w-0 flex-[1_1_180px] whitespace-normal break-words text-data">{priorText(r)}</span>
                        <button type="button" className="btn btn-secondary btn-sm" aria-expanded={open === r.channel.id} onClick={() => setOpen(open === r.channel.id ? null : r.channel.id)}>Chỉnh prior</button>
                      </div>
                    </td>
                  </tr>
                  {open === r.channel.id && (
                    <tr>
                      <td colSpan={5} className="td bg-surface-card">
                        <PriorPanel projectId={projectId} row={r} onCancel={() => setOpen(null)} onApply={(p) => { set(r.channel.id, { roi_prior: p }); setOpen(null); }} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
        {sel && <Shapes row={sel} />}
      </div>
      <div className="flex flex-wrap items-center justify-end gap-3">
        {msg.text && <span role={msg.type === "err" ? "alert" : "status"} className={`text-data ${msg.type === "err" ? "text-critical-text" : "text-good-text"}`}>{msg.text}</span>}
        <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => setConfirmReset(true)}>Khôi phục mặc định</button>
        {resetDialog}
        {lagBad && <span role="alert" className="text-data text-critical-text">Lag tối đa phải là số nguyên từ 1 đến 60.</span>}
        {dirty && !lagBad && <span role="status" className="text-data text-warning-text">Có thay đổi chưa lưu</span>}
        <button type="button" className="btn btn-primary btn-sm" disabled={busy || !dirty || lagBad} onClick={save}>{busy ? "Đang lưu…" : "Lưu cấu hình"}</button>
      </div>
    </>
  );
}

export default function TransformsSection({ projectId, query, onChanged, dataset, onDirtyChange }) {
  const groups = (dataset?.groups ?? []).filter((g) => g.status === "applied");
  return (
    <section id="transforms" className="card flex scroll-mt-4 flex-col gap-4 px-6 py-5">
      <div className="flex flex-col gap-0.5">
        <h2 className="m-0 text-section-title">Adstock &amp; bão hòa theo kênh</h2>
        <span className="text-caption text-ink-secondary">
          Mỗi kênh: chọn dạng hàm ở 3 cột đầu; prior ROI mặc định là prior học được từ dữ liệu ngành (nếu khớp kênh, không thì prior mặc định), bấm “Chỉnh prior” để đổi hoặc tự nhập. Thay đổi chỉ áp dụng cho dự án này.
        </span>
      </div>
      {groups.length > 0 && (
        <p role="note" className="m-0 rounded-md border border-line bg-surface-page p-3 text-data">
          Đã gộp ở Bước 1: {groups.map((g) => <strong key={g.id} className="font-semibold">{g.name} ({g.column_name}) </strong>)}— mô hình chỉ fit cột gộp, không fit các kênh thành phần nên bảng dưới chỉ có một dòng cho mỗi nhóm.
        </p>
      )}
      <AsyncView query={query} errorTitle="Không tải được cấu hình kênh">
        {(data) => {
          const { rows, options } = readTransforms(data);
          return <TransformsTable projectId={projectId} rows={rows} options={options} onChanged={onChanged} onDirtyChange={onDirtyChange} />;
        }}
      </AsyncView>
    </section>
  );
}
