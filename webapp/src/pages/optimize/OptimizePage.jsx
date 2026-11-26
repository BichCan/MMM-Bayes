import HelpTip from "../../components/ui/HelpTip.jsx";
import { useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import AppShell, { PageHeader } from "../../components/layout/AppShell.jsx";
import AmountInput from "../../components/ui/AmountInput.jsx";
import { AsyncView } from "../../components/ui/AsyncState.jsx";
import ConfirmDialog from "../../components/ui/ConfirmDialog.jsx";
import { apiMockMode } from "../../api/client.js";
import { modelApi } from "../../api/model.js";
import { optimizeApi, scenarioToCsv } from "../../api/optimize.js";
import { reportApi } from "../../api/report.js";
import { useApi } from "../../hooks/useApi.js";
import { isProjectMissing, useProject } from "../../hooks/useProject.js";
import { emit } from "../../lib/bus.js";
import { formatAmount, parseAmount } from "../../lib/format.js";
import { colorOf, Evidence, fmt, fmtInt, hdiLabel, STRIPES, Swatch, UnreliableTag } from "../report/ui.jsx";

const dmy = (s) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : "");
const daysBetween = (a, b) => Math.round((new Date(`${b}T00:00:00Z`) - new Date(`${a}T00:00:00Z`)) / 86_400_000) + 1;
const num = parseAmount;
const amt = (n) => formatAmount(Math.round(n));
const sign = (n) => (n > 0 ? "+" : n < 0 ? "−" : "");
const pctText = (r) => `${sign(r)}${Math.abs(r * 100).toFixed(1).replace(".", ",")}%`;

function defaultsFor(channels, N) {
  const out = {};
  for (const c of channels) {
    const total = c.current_daily * N;
    const narrow = c.evidence === "insufficient";
    out[c.id] = { min: amt(total * (narrow ? 0.9 : 0.6)), max: amt(total * (narrow ? 1.1 : 1.4)) };
  }
  return out;
}

function Form({ projectId, fitId, defaults, unit, onResult, onReset }) {
  const [from, setFrom] = useState(defaults.from);
  const [to, setTo] = useState(defaults.to);
  const N = from && to && to >= from ? daysBetween(from, to) : 0;
  const [budget, setBudget] = useState(() => amt(defaults.channels.reduce((a, c) => a + c.current_daily, 0) * daysBetween(defaults.from, defaults.to)));
  const [cons, setCons] = useState(() => defaultsFor(defaults.channels, daysBetween(defaults.from, defaults.to)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const B = num(budget);
  const sumMin = defaults.channels.reduce((a, c) => a + (num(cons[c.id]?.min) || 0), 0);
  const sumMax = defaults.channels.reduce((a, c) => a + (num(cons[c.id]?.max) || 0), 0);
  const infeasible = B > 0 && (sumMin > B ? `Không khả thi: tổng tối thiểu (${fmtInt(sumMin)}) lớn hơn ngân sách (${fmtInt(B)}).` : sumMax < B ? `Không khả thi: tổng tối đa (${fmtInt(sumMax)}) nhỏ hơn ngân sách (${fmtInt(B)}).` : "");
  const badRange = defaults.channels.find((c) => num(cons[c.id]?.max) < num(cons[c.id]?.min));
  const badNumber = Number.isNaN(B) || defaults.channels.some((c) => Number.isNaN(num(cons[c.id]?.min)) || Number.isNaN(num(cons[c.id]?.max)));
  const badDates = from && to && to < from;
  const signature = JSON.stringify([B, from, to, defaults.channels.map((c) => [num(cons[c.id]?.min), num(cons[c.id]?.max)])]);
  const [ranWith, setRanWith] = useState(null);
  const stale = ranWith !== null && ranWith !== signature;

  async function run() {
    setBusy(true);
    setError("");
    try {
      const body = {
        budget: B,
        from,
        to,
        constraints: defaults.channels.map((c) => ({ channel: c.id, min: num(cons[c.id].min) || 0, max: num(cons[c.id].max) || 0 })),
      };
      const r = await optimizeApi.run({ params: { id: fitId }, body });
      setRanWith(signature);
      onResult(r, { from, to });
      emit("project");
    } catch (err) {
      setError(err.message);
      setRanWith(null);
      onReset();
    } finally {
      setBusy(false);
    }
  }

  const setCon = (id, key, v) => setCons((c) => ({ ...c, [id]: { ...c[id], [key]: v } }));

  return (
    <aside aria-label="Tham số tối ưu" className="box-border flex w-full flex-col gap-4 border-r border-line bg-surface-card px-5 py-6 text-ink">
      <div className="flex flex-col gap-1">
        <h2 className="m-0 text-section-title">Tham số</h2>
        <span className="text-caption text-ink-secondary">Đơn vị tiền: {unit}</span>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor="bud" className="field-label">Tổng ngân sách ({unit}) <span className="text-critical-text">*</span></label>
        <AmountInput id="bud" value={budget} onChange={setBudget} />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-1"><label htmlFor="from" className="field-label">Từ ngày</label><input id="from" type="date" className="field font-mono" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
        <div className="flex flex-col gap-1"><label htmlFor="to" className="field-label">Đến ngày</label><input id="to" type="date" className="field font-mono" value={to} onChange={(e) => setTo(e.target.value)} /></div>
      </div>
      {N > 0 && <span className="-mt-2 text-caption text-ink-muted">{N} ngày, {dmy(from)} – {dmy(to)}</span>}
      {badDates && <span role="alert" className="-mt-2 text-caption text-critical-text">“Đến ngày” phải sau hoặc bằng “Từ ngày”.</span>}

      <div className="flex flex-col gap-2">
        <span className="text-label">Ràng buộc theo kênh ({unit})</span>
        <div className="grid grid-cols-[1fr_100px_100px] items-start gap-x-2 gap-y-1.5">
          <span className="text-caption text-ink-secondary">Kênh</span><span className="text-caption text-ink-secondary">Tối thiểu</span><span className="text-caption text-ink-secondary">Tối đa</span>
          {defaults.channels.map((c) => (
            <ConstraintRow key={c.id} c={c} v={cons[c.id]} onChange={(k, v) => setCon(c.id, k, v)} />
          ))}
        </div>
        <span className="text-caption text-ink-muted">Kênh “không đủ bằng chứng” nên giữ biên hẹp quanh mức hiện tại. Giá trị ban đầu chỉ là gợi ý, bạn tự chỉnh.</span>
      </div>

      {(infeasible || badRange) && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{infeasible || `Ràng buộc của ${badRange.name}: tối đa phải lớn hơn hoặc bằng tối thiểu.`}</p>}
      {error && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{error}</p>}
      <div className="sticky bottom-0 -mx-5 -mb-6 flex flex-col gap-2 border-t border-line bg-surface-card px-5 py-3">
        {stale && <span role="status" className="text-caption text-warning-text">Tham số đã đổi so với lần tính gần nhất. Kết quả bên phải vẫn theo tham số cũ cho tới khi bạn tính lại.</span>}
        <button type="button" className="btn btn-primary" disabled={busy || badNumber || !(B > 0) || N === 0 || !!infeasible || !!badRange} onClick={run}>{busy ? "Đang tính…" : stale ? "Tính lại phân bổ đề xuất" : "Tính phân bổ đề xuất"}</button>
      </div>
    </aside>
  );
}

function ConstraintRow({ c, v, onChange }) {
  return (
    <>
      <span className="flex items-center gap-1.5 text-data"><Swatch color={colorOf(c.index)} insufficient={c.evidence === "insufficient"} />{c.name}</span>
      <label className="sr-only" htmlFor={`n-${c.id}`}>Tối thiểu {c.name}</label>
      <AmountInput id={`n-${c.id}`} className="field min-h-[34px] w-full px-2 font-mono" value={v.min} onChange={(x) => onChange("min", x)} />
      <label className="sr-only" htmlFor={`x-${c.id}`}>Tối đa {c.name}</label>
      <AmountInput id={`x-${c.id}`} className="field min-h-[34px] w-full px-2 font-mono" value={v.max} onChange={(x) => onChange("max", x)} />
    </>
  );
}

function Expected({ r, sim, unit, meta, pending }) {
  const hdi = hdiLabel(meta.hdi_prob);
  const d = (sim ?? r).delta;
  const p = (sim ?? r).p_better;
  const prop = sim ? sim.expected : r.expected_proposed;
  return (
    <section aria-label="Doanh thu dự kiến" className="readout grid-cols-[repeat(auto-fit,minmax(240px,1fr))]">
      <div className="card flex flex-col gap-1.5 p-5">
        <span className="text-caption text-ink-secondary">Doanh thu dự kiến, phân bổ hiện tại</span>
        <span className="font-mono text-metric">{fmtInt(r.expected_current.mean)}</span>
        <span className="font-mono text-caption text-ink-muted">{hdi}: {fmtInt(r.expected_current.hdi_low)} – {fmtInt(r.expected_current.hdi_high)} {unit}</span>
      </div>
      <div className={`card flex flex-col gap-1.5 p-5 ${pending ? "opacity-50" : ""}`}>
        <span className="text-caption text-ink-secondary">Doanh thu dự kiến, {sim ? "chỉnh tay" : "đề xuất"}{pending ? " (chưa tính lại theo số chỉnh tay)" : ""}</span>
        <span className="font-mono text-metric">{fmtInt(prop.mean)}</span>
        <span className="font-mono text-caption text-ink-muted">{hdi}: {fmtInt(prop.hdi_low)} – {fmtInt(prop.hdi_high)} {unit}</span>
      </div>
      <div className={`card flex flex-col gap-1.5 p-5 ${pending ? "opacity-50" : ""}`}>
        <span className="flex items-center gap-1.5 text-caption text-ink-secondary">Chênh lệch<HelpTip label="Chênh lệch" text="Khoảng chênh lệch tính trên cùng mẫu posterior, nên hẹp hơn hiệu của hai khoảng riêng lẻ." /></span>
        <span className="font-mono text-metric">{pctText(d.pct.mean)}</span>
        <span className="font-mono text-caption text-ink-muted">{hdi}: {pctText(d.pct.hdi_low)} – {pctText(d.pct.hdi_high)}, P(tốt hơn) {Math.round(p * 100)}%</span>
        <UnreliableTag meta={meta} />
      </div>
    </section>
  );
}

function Pairs({ r, unit }) {
  const max = Math.max(...r.channels.flatMap((c) => [c.current, c.proposed]), 1);
  return (
    <section className="card flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="m-0 text-section-title">Hiện tại và đề xuất</h2>
        <span className="flex gap-4 text-caption text-ink-secondary">
          <span className="inline-flex items-center gap-1.5"><span className="inline-block h-2.5 w-4 rounded-sm bg-line-strong" />Hiện tại</span>
          <span className="inline-flex items-center gap-1.5"><span className="inline-block h-2.5 w-4 rounded-sm bg-brand" />Đề xuất</span>
        </span>
      </div>
      {r.channels.map((c) => {
        const ins = c.evidence === "insufficient";
        const bar = (v, color) => (
          <span className="flex items-center gap-2">
            <span className="block h-3 rounded-sm" style={{ width: `${(v / max) * 100}%`, background: ins ? STRIPES : color, border: ins ? "1px solid #869490" : undefined, minWidth: 2 }} />
            <span className="font-mono text-caption">{fmtInt(v)}</span>
          </span>
        );
        return (
          <div key={c.id} className="grid grid-cols-[170px_1fr] items-center gap-3 max-md:grid-cols-1">
            <span className="flex items-center gap-2 text-body">{c.name}{ins && <span className="text-caption text-ink-muted">(chưa đủ bằng chứng)</span>}</span>
            <span className="flex flex-col gap-1">{bar(c.current, "#869490")}{bar(c.proposed, colorOf(c.index))}</span>
          </div>
        );
      })}
      <span className="text-caption text-ink-muted">{unit} cho cả giai đoạn. Thanh sọc = kênh “không đủ bằng chứng”.</span>
    </section>
  );
}

function Manual({ projectId, fitId, r, ctx, unit, meta, sim, setSim, pending, setPending, onSaved }) {
  const [values, setValues] = useState(() => Object.fromEntries(r.channels.map((c) => [c.id, amt(c.proposed)])));
  const [edited, setEdited] = useState(new Set());
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState({ type: "", text: "" });
  const [name, setName] = useState("");

  const manualOf = (c) => num(values[c.id]) || 0;
  const totals = useMemo(() => ({
    current: r.channels.reduce((a, c) => a + c.current, 0),
    proposed: r.channels.reduce((a, c) => a + c.proposed, 0),
    manual: r.channels.reduce((a, c) => a + (num(values[c.id]) || 0), 0),
  }), [r, values]);
  const badNumber = r.channels.some((c) => Number.isNaN(num(values[c.id])));
  const diff = Math.round(totals.manual - r.budget);
  const matches = diff === 0 && !badNumber;
  const saveBlock = badNumber ? "Còn ô chỉnh tay chưa đọc được số." : !matches ? "Tổng chỉnh tay phải khớp ngân sách mới lưu được." : pending ? "Hãy bấm “Tính lại kết quả dự kiến” trước khi lưu, để doanh thu dự kiến đúng với số chỉnh tay." : "";

  function setVal(id, v) {
    setValues((s) => ({ ...s, [id]: v }));
    setEdited((s) => new Set(s).add(id));
    setSim(null);
    setPending(true);
    setMsg({ type: "", text: "" });
  }

  function rebalance() {
    const free = r.channels.filter((c) => !edited.has(c.id));
    const pool = free.length ? free : r.channels;
    const sum = pool.reduce((a, c) => a + manualOf(c), 0);
    if (sum <= 0) return setMsg({ type: "err", text: "Không có kênh nào để cân lại." });
    const next = { ...values };
    let left = diff;
    pool.forEach((c, i) => {
      const cut = i === pool.length - 1 ? left : Math.round((diff * manualOf(c)) / sum);
      next[c.id] = amt(Math.max(0, manualOf(c) - cut));
      left -= cut;
    });
    setValues(next);
    setSim(null);
    setPending(true);
  }

  function reset() {
    setValues(Object.fromEntries(r.channels.map((c) => [c.id, amt(c.proposed)])));
    setEdited(new Set());
    setSim(null);
    setPending(false);
    setMsg({ type: "", text: "" });
  }

  async function recompute() {
    setBusy("sim");
    setMsg({ type: "", text: "" });
    try {
      setSim(await optimizeApi.simulate({ params: { id: fitId }, body: { allocation: r.channels.map((c) => ({ channel: c.id, amount: manualOf(c) })), from: ctx.from, to: ctx.to } }));
      setPending(false);
    } catch (err) {
      setMsg({ type: "err", text: err.message });
    } finally {
      setBusy("");
    }
  }

  async function save() {
    if (saveBlock) return;
    setBusy("save");
    setMsg({ type: "", text: "" });
    try {
      await optimizeApi.scenarios.create({
        params: { id: projectId },
        body: { name, budget: r.budget, from: ctx.from, to: ctx.to, allocation: r.channels.map((c) => ({ channel: c.id, name: c.name, current: c.current, proposed: c.proposed, manual: manualOf(c) })), expected: sim?.expected ?? r.expected_proposed },
      });
      setName("");
      onSaved();
      setMsg({ type: "ok", text: "Đã lưu kịch bản" });
    } catch (err) {
      setMsg({ type: "err", text: err.message });
    } finally {
      setBusy("");
    }
  }

  function exportCsv() {
    const url = URL.createObjectURL(new Blob([scenarioToCsv(r.channels.map((c) => ({ name: c.name, current: c.current, proposed: c.proposed, manual: manualOf(c) })), unit)], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "kich-ban-phan-bo-ngan-sach.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  const delta = (v, base) => `${sign(v - base)}${fmtInt(Math.abs(v - base))} ${unit} (${base ? pctText((v - base) / base) : "—"})`;

  return (
    <>
      <section className="card flex flex-col gap-3 px-0">
        <div className="flex flex-wrap items-start justify-between gap-3 px-6">
          <div className="flex flex-col gap-0.5"><h2 className="m-0 text-section-title">Chi tiết và chỉnh tay</h2><span className="text-caption text-ink-secondary">Sửa cột “Chỉnh tay” rồi bấm “Tính lại”.</span></div>
          <span className={`text-label ${matches ? "text-good-text" : diff > 0 ? "text-critical-text" : "text-warning-text"}`}>{matches ? "Chỉnh tay khớp ngân sách" : diff > 0 ? `Chỉnh tay vượt ngân sách ${fmtInt(diff)} ${unit}, xem dòng Tổng` : `Chỉnh tay còn dư ${fmtInt(-diff)} ${unit}, xem dòng Tổng`}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse">
            <thead>
              <tr><th className="th pl-6">Kênh</th><th className="th text-right">Hiện tại</th><th className="th text-right">Đề xuất</th><th className="th text-right">ROI biên tại đề xuất ({hdiLabel(meta.hdi_prob)})</th><th className="th">Chỉnh tay</th><th className="th pr-6 text-right" title="Số tiền chỉnh tay (hoặc đề xuất) trừ số tiền hiện tại của kênh.">Chỉnh tay so với hiện tại</th></tr>
            </thead>
            <tbody>
              {r.channels.map((c) => {
                const ins = c.evidence === "insufficient";
                return (
                  <tr key={c.id} style={ins ? { background: "linear-gradient(0deg, rgba(195,194,183,.12), rgba(195,194,183,.12))" } : undefined}>
                    <td className="td pl-6"><span className="flex items-center gap-2"><Swatch color={colorOf(c.index)} insufficient={ins} />{c.name}{ins && <Evidence row={c} />}</span>{c.note && <span className="mt-0.5 block text-caption text-ink-secondary">{c.note}</span>}</td>
                    <td className="td text-right font-mono">{fmtInt(c.current)}</td>
                    <td className="td text-right font-mono">{fmtInt(c.proposed)}</td>
                    <td className="td text-right font-mono">{fmt(sim ? sim.mroi[c.id].mean : c.mroi_at_proposed.mean, 2)} <span className="text-caption text-ink-muted">({fmt(sim ? sim.mroi[c.id].hdi_low : c.mroi_at_proposed.hdi_low, 2)}–{fmt(sim ? sim.mroi[c.id].hdi_high : c.mroi_at_proposed.hdi_high, 2)})</span></td>
                    <td className="td">
                      <label className="sr-only" htmlFor={`m-${c.id}`}>Chỉnh tay {c.name}</label>
                      <AmountInput id={`m-${c.id}`} className="field min-h-[34px] w-32 px-2 font-mono" value={values[c.id]} onChange={(x) => setVal(c.id, x)} />
                    </td>
                    <td className="td pr-6 text-right font-mono text-data">{delta(manualOf(c), c.current)}</td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-line">
                <td className="td pl-6 font-semibold">Tổng <span className="text-caption font-normal text-ink-muted">ngân sách đặt ra {fmtInt(r.budget)}</span></td>
                <td className="td text-right font-mono">{fmtInt(totals.current)}<div className="text-caption text-ink-muted">{Math.abs(totals.current - r.budget) < 1 ? "khớp" : `lệch ${fmtInt(totals.current - r.budget)}`}</div></td>
                <td className="td text-right font-mono">{fmtInt(totals.proposed)}<div className="text-caption text-good-text">{Math.abs(totals.proposed - r.budget) < 2 ? "khớp" : `lệch ${fmtInt(totals.proposed - r.budget)}`}</div></td>
                <td className="td" />
                <td className={`td font-mono ${matches ? "text-good-text" : diff > 0 ? "text-critical-text" : "text-warning-text"}`}>{fmtInt(totals.manual)}<div className="text-caption">{matches ? "khớp" : diff > 0 ? `vượt ${fmtInt(diff)}` : `dư ${fmtInt(-diff)}`}</div></td>
                <td className="td pr-6 text-right font-mono">{sign(totals.manual - r.budget)}{fmtInt(Math.abs(totals.manual - r.budget))} {unit}</td>
              </tr>
              <tr>
                <td colSpan={6} className="px-6 pb-2 text-caption text-ink-secondary">{badNumber ? "Còn ô chỉnh tay chưa đọc được số." : matches ? "Tổng khớp ngân sách; có thể tính lại kết quả." : diff > 0 ? `Giảm ${fmtInt(diff)} ${unit} ở kênh khác hoặc bấm “Cân lại theo ngân sách”.` : `Tăng ${fmtInt(-diff)} ${unit} ở kênh khác hoặc bấm “Cân lại theo ngân sách”.`}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 px-6">
          <button type="button" className="btn btn-secondary" onClick={reset}>Đặt lại theo đề xuất</button>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="btn btn-secondary" disabled={matches || badNumber} onClick={rebalance}>Cân lại theo ngân sách</button>
            <button type="button" className={`btn ${pending && matches ? "btn-primary" : "btn-secondary"}`} disabled={!matches || busy === "sim"} title={matches ? undefined : "Tổng chỉnh tay phải khớp ngân sách"} onClick={recompute}>{busy === "sim" ? "Đang tính…" : "Tính lại kết quả dự kiến"}</button>
            <button type="button" className="btn btn-secondary" onClick={exportCsv}>Xuất CSV</button>
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-3 border-t border-line px-6 pt-3">
          <div className="flex min-w-[220px] flex-col gap-1">
            <label htmlFor="sc-name" className="text-label">Lưu kịch bản</label>
            <input id="sc-name" className="field" placeholder="Tên kịch bản, VD: Tăng PMax" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <button type="button" className="btn btn-secondary" disabled={!name.trim() || busy === "save" || !!saveBlock} aria-describedby={saveBlock ? "sc-block" : undefined} onClick={save}>Lưu kịch bản</button>
          {saveBlock && <span id="sc-block" className="text-caption text-warning-text">{saveBlock}</span>}
          {msg.text && <span role={msg.type === "err" ? "alert" : "status"} className={`text-data ${msg.type === "err" ? "text-critical-text" : "text-good-text"}`}>{msg.text}</span>}
        </div>
      </section>
    </>
  );
}

function downloadCsv(name, rows, unit) {
  const url = URL.createObjectURL(new Blob([scenarioToCsv(rows, unit)], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

function ScenarioRow({ s, unit, onDelete }) {
  const [open, setOpen] = useState(false);
  const total = s.allocation.reduce((a, r) => a + (Number(r.manual) || 0), 0);
  const off = Math.round(total - s.budget);
  return (
    <li className="flex flex-col gap-2 border-t border-line py-2.5 text-data">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span>
          <strong className="font-semibold">{s.name}</strong>{" "}
          <span className="text-ink-muted">{dmy(s.from)} – {dmy(s.to)}, ngân sách {fmtInt(s.budget)} {unit}, doanh thu dự kiến {fmtInt(s.expected.mean)} ({fmtInt(s.expected.hdi_low)}–{fmtInt(s.expected.hdi_high)})</span>
          {off !== 0 && <span className="ml-1 text-warning-text">tổng phân bổ {fmtInt(total)} không khớp ngân sách; doanh thu dự kiến có thể không ứng với phân bổ này</span>}
        </span>
        <span className="flex gap-2">
          <button type="button" className="btn btn-secondary btn-sm" aria-expanded={open} onClick={() => setOpen((v) => !v)}>{open ? "Ẩn phân bổ" : "Xem phân bổ"}</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => downloadCsv(s.name, s.allocation, unit)}>Xuất CSV</button>
          <button type="button" className="btn btn-secondary btn-sm text-critical-text" aria-label={`Xóa kịch bản ${s.name}`} onClick={() => onDelete(s)}>Xóa</button>
        </span>
      </div>
      {open && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[420px] border-collapse">
            <thead><tr><th className="th">Kênh</th><th className="th text-right">Hiện tại</th><th className="th text-right">Đề xuất</th><th className="th text-right">Đã lưu</th></tr></thead>
            <tbody>
              {s.allocation.map((r) => (
                <tr key={r.channel ?? r.name}><td className="td">{r.name}</td><td className="td text-right font-mono">{fmtInt(r.current)}</td><td className="td text-right font-mono">{fmtInt(r.proposed)}</td><td className="td text-right font-mono">{fmtInt(r.manual)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </li>
  );
}

function Scenarios({ projectId, version, unit }) {
  const [gone, setGone] = useState(0);
  const [target, setTarget] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const q = useApi((o) => optimizeApi.scenarios.list({ ...o, params: { id: projectId } }), [projectId, version, gone], { isEmpty: (d) => d.length === 0 });

  async function remove() {
    setBusy(true);
    setError("");
    try {
      await optimizeApi.scenarios.remove({ params: { id: projectId, sid: target.id } });
      setTarget(null);
      setGone((n) => n + 1);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card flex flex-col gap-2">
      <h2 className="m-0 text-section-title">Kịch bản đã lưu</h2>
      <AsyncView query={q} empty={<span className="text-data text-ink-muted">Chưa có kịch bản nào. Tính phân bổ rồi đặt tên và bấm “Lưu kịch bản”.</span>} errorTitle="Không tải được kịch bản">
        {(all) => {
          const list = all.filter((s) => s.expected && s.from && s.to && Array.isArray(s.allocation));
          if (!list.length) return <span className="text-data text-ink-muted">Chưa có kịch bản nào đọc được.</span>;
          return <ul className="m-0 flex list-none flex-col p-0">{list.map((s) => <ScenarioRow key={s.id} s={s} unit={unit} onDelete={(x) => { setError(""); setTarget(x); }} />)}</ul>;
        }}
      </AsyncView>
      <ConfirmDialog open={!!target} title="Xóa kịch bản?" busy={busy} error={error} onConfirm={remove} onCancel={() => setTarget(null)}>
        Kịch bản “{target?.name}” sẽ bị xóa hẳn và không khôi phục được.
      </ConfirmDialog>
    </section>
  );
}

function OptimizeBody({ projectId, latest }) {
  const fitId = latest.fit_id;
  const meta = useApi((o) => reportApi.meta({ ...o, params: { id: fitId } }), [fitId], { isEmpty: () => false });
  const defaults = useApi((o) => optimizeApi.defaults({ ...o, params: { id: fitId } }), [fitId], { isEmpty: () => false });
  const [result, setResult] = useState(null);
  const [ctx, setCtx] = useState(null);
  const [sim, setSim] = useState(null);
  const [pending, setPending] = useState(false);
  const [saved, setSaved] = useState(0);
  const resultRef = useRef(null);

  function showResult(r, c) {
    setResult(r);
    setCtx(c);
    setSim(null);
    setPending(false);
    requestAnimationFrame(() => {
      const calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      resultRef.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
      resultRef.current?.focus({ preventScroll: true });
    });
  }

  return (
    <AsyncView query={meta} errorTitle="Không tải được kết quả fit">
      {(m) => {
        const unit = m.currency ?? "đơn vị tiền";
        return (
          <AsyncView query={defaults} errorTitle="Không tải được tham số mặc định">
            {(d) => (
              <div className="-m-8 flex flex-wrap items-stretch">
                <div className="flex max-w-full flex-[1_1_340px] lg:max-w-[360px]">
                  <Form key={fitId} projectId={projectId} fitId={fitId} defaults={d} unit={unit} onResult={showResult} onReset={() => setResult(null)} />
                </div>
                <div className="box-border flex min-w-0 flex-[999_1_560px] flex-col gap-5 p-8">
                  <PageHeader
                    title="Tối ưu ngân sách"
                    description={result ? `Đề xuất phân bổ ${fmtInt(result.budget)} ${unit} cho ${dmy(ctx.from)} – ${dmy(ctx.to)} để tối đa doanh thu kỳ vọng.` : "Nhập tham số ở cột trái rồi bấm “Tính phân bổ đề xuất”."}
                  />
                  {!m.reliable && (
                    <p role="note" className="m-0 rounded-md border border-warning-text bg-warning-bg p-3 text-data">Kết quả fit chưa đáng tin (chẩn đoán không đạt). Mọi con số dưới đây chỉ để tham khảo.</p>
                  )}
                  {result ? (
                    <div ref={resultRef} tabIndex={-1} aria-label="Kết quả phân bổ đề xuất" className="flex scroll-mt-4 flex-col gap-5 outline-none">
                      <Expected r={result} sim={sim} unit={unit} meta={m} pending={pending} />
                      <Pairs r={result} unit={unit} />
                      <Manual key={`${result.budget}-${result.expected_proposed.mean}-${ctx.from}-${ctx.to}`} projectId={projectId} fitId={fitId} r={result} ctx={ctx} unit={unit} meta={m} sim={sim} setSim={setSim} pending={pending} setPending={setPending} onSaved={() => setSaved((n) => n + 1)} />
                    </div>
                  ) : (
                    <section className="card flex flex-col items-center gap-2 px-6 py-12 text-center">
                      <h2 className="m-0 text-section-title">Chưa có phân bổ đề xuất</h2>
                      <p className="m-0 max-w-[420px] text-body text-ink-secondary">Hệ thống chỉ tính khi bạn bấm “Tính phân bổ đề xuất”.</p>
                    </section>
                  )}
                  <Scenarios projectId={projectId} version={saved} unit={unit} />
                  <p className="m-0 text-caption text-ink-muted">{apiMockMode === "on" ? "Số liệu minh hoạ từ bản giả lập. " : ""}Mọi con số kết quả kèm {hdiLabel(m.hdi_prob)}.</p>
                  <nav aria-label="Chuyển bước" className="flex justify-start"><Link to={`/projects/${projectId}/report`} className="btn btn-secondary">← Quay lại Báo cáo</Link></nav>
                </div>
              </div>
            )}
          </AsyncView>
        );
      }}
    </AsyncView>
  );
}

export default function OptimizePage() {
  const { projectId } = useParams();
  const project = useProject(projectId);
  const latest = useApi((o) => modelApi.latestResult({ ...o, params: { id: projectId } }), [projectId], { isEmpty: () => false });
  const modelUrl = `/projects/${projectId}/model`;
  const locked = (title, text, to, action) => (
    <>
      <PageHeader title="Tối ưu ngân sách" />
      <section className="card flex flex-col items-center gap-3 px-6 py-10 text-center">
        <h2 className="m-0 text-section-title">{title}</h2>
        <p className="m-0 max-w-[460px] text-body text-ink-secondary">{text}</p>
        <Link to={to} className="btn btn-primary">{action}</Link>
      </section>
    </>
  );

  return (
    <AppShell
      mode="project"
      notFound={isProjectMissing(project)}
      active="optimization"
      status={project.data?.status ?? "none"}
      crumbs={[{ label: "Dự án", to: "/projects" }, { label: project.data?.name ?? `#${projectId}` }, { label: "Tối ưu ngân sách" }]}
    >
      <AsyncView query={latest} errorTitle="Không tải được kết quả fit">
        {(l) =>
          !l
            ? locked("Chưa có kết quả để tối ưu", "Hãy chạy fit ở Bước 4. Tối ưu ngân sách dùng đường phản hồi của lần fit gần nhất.", modelUrl, "Về Bước 4, Huấn luyện mô hình")
            : !l.passed && !l.acknowledged_unreliable
              ? locked("Kết quả đang bị khóa", `Lần fit #${l.number} không đạt ngưỡng chẩn đoán. Chọn vẫn xem kết quả ở tab Chẩn đoán hoặc fit lại.`, `${modelUrl}?tab=diag`, "Mở tab Chẩn đoán")
              : <OptimizeBody projectId={projectId} latest={l} />
        }
      </AsyncView>
    </AppShell>
  );
}
