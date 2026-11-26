import HelpTip from "../../components/ui/HelpTip.jsx";
import { useState } from "react";
import { AsyncView, ChartSkeleton, EmptyState, ReadoutSkeleton, TableSkeleton } from "../../components/ui/AsyncState.jsx";
import { Uncertain } from "../../components/ui/Uncertain.jsx";
import { apiMockMode } from "../../api/client.js";
import { reportApi } from "../../api/report.js";
import { useApi } from "../../hooks/useApi.js";
import { COMPONENT_COLORS, DecompChart, FitChart, Forest, forestAxisMax, ResponseCurve } from "./charts.jsx";
import { colorOf, Evidence, fmt, hdiLabel, pct, SectionHead, Swatch, UnreliableTag } from "./ui.jsx";

function Card({ label, help, children, foot }) {
  return (
    <div className="card flex flex-col gap-1.5 p-5">
      <span className="flex items-center gap-1.5 text-caption text-ink-secondary">
        {label}
        {help && <HelpTip text={help} label={label} />}
      </span>
      {children}
      {foot}
    </div>
  );
}

const HDI_NOTES = {
  sum_of_bounds: "Khoảng xấp xỉ: cộng cận của từng kênh, rộng hơn thực tế. Fit lại để có khoảng chính xác.",
  per_draw_scaled: "Khoảng xấp xỉ: quy từ cả giai đoạn huấn luyện theo tỷ trọng trong kỳ đã chọn.",
};

const stepLabel = (meta) => (meta.step_days === 7 ? "tuần" : meta.step_days > 1 ? `${meta.step_days} ngày` : "ngày");

const MAX_PLAUSIBLE_ADS_PCT = 100;
const isImplausible = (s) => (s?.revenue_from_ads_pct?.mean ?? 0) > MAX_PLAUSIBLE_ADS_PCT;
const ROI_NOTE = "ROI ở đây tính trên doanh thu, chưa trừ giá vốn. Muốn có lãi thật, ROI phải lớn hơn 1 ÷ biên lợi nhuận gộp (ví dụ biên 40% thì cần ROI > 2,5).";

function Summary({ q, meta }) {
  const hdi = hdiLabel(meta.hdi_prob);
  return (
    <section aria-label="Chỉ số chính" className="readout grid-cols-[repeat(auto-fit,minmax(260px,1fr))]">
      <AsyncView loading={<ReadoutSkeleton />} query={q} errorTitle="Không tải được tóm tắt">
        {(s) => (
          <>
            <Card label="Doanh thu do quảng cáo">
              <span className="font-mono text-metric">{fmt(s.revenue_from_ads_pct.mean, 0)}%</span>
              <span className="font-mono text-caption text-ink-muted">{hdi}: {fmt(s.revenue_from_ads_pct.hdi_low, 0)}% – {fmt(s.revenue_from_ads_pct.hdi_high, 0)}%</span>
              {HDI_NOTES[s.hdi_method] && <span className="text-caption text-ink-muted">{HDI_NOTES[s.hdi_method]}</span>}
              {isImplausible(s) && (
                <span role="alert" className="rounded-md border border-critical-text bg-critical-bg p-2 text-caption text-critical-text">
                  Không hợp lý: quảng cáo không thể tạo ra hơn 100% doanh thu. Mô hình đang gán cho quảng cáo cả phần doanh thu nền. Đừng dùng các con số ROI bên dưới; hãy xem lại cấu hình (prior, mùa vụ, sự kiện) và fit lại.
                </span>
              )}
              <UnreliableTag meta={meta} />
            </Card>
            <Card label="ROI tổng các kênh" help={`Doanh thu tăng thêm nhờ quảng cáo chia cho chi tiêu quảng cáo. ROI > 1 nghĩa là doanh thu mang về lớn hơn số đã chi. ${ROI_NOTE}`}>
              <span className="font-mono text-metric">{fmt(s.roi_total.mean)}</span>
              <span className="font-mono text-caption text-ink-muted">{hdi}: {fmt(s.roi_total.hdi_low)} – {fmt(s.roi_total.hdi_high)}</span>
              {s.hdi_method === "sum_of_bounds" && <span className="text-caption text-ink-muted">{HDI_NOTES.sum_of_bounds}</span>}
              <UnreliableTag meta={meta} />
            </Card>
            <Card label="Kênh chưa đủ bằng chứng">
              <span className="font-mono text-metric">{s.insufficient_channels.length} / {s.total_channels}</span>
              <span className="text-caption text-ink-secondary">{s.insufficient_channels.length ? `${s.insufficient_channels.join(", ")}: đây là kết quả hợp lệ, không phải lỗi` : "Mọi kênh đủ bằng chứng"}</span>
            </Card>
          </>
        )}
      </AsyncView>
    </section>
  );
}

function FitSection({ fitId, period, meta }) {
  const q = useApi((o) => reportApi.fitVsActual({ ...o, params: { id: fitId }, query: { period } }), [fitId, period], { isEmpty: (d) => d.points.length === 0 });
  const step = stepLabel(meta);
  const unit = `${meta.currency ?? "đơn vị tiền"} / ${step}`;
  return (
    <section className="card flex flex-col gap-3">
      <SectionHead title="Doanh thu thật và dự đoán" hint={unit} meta={meta}>
        <div className="flex flex-wrap items-center gap-4 text-caption text-ink-secondary">
          <span className="inline-flex items-center gap-1.5"><span className="inline-block h-0.5 w-4 bg-ink-secondary" />Thực tế</span>
          <span className="inline-flex items-center gap-1.5"><span className="inline-block h-0.5 w-4" style={{ background: "#2a78d6" }} />Dự đoán (trung vị)</span>
          {q.data?.coverage != null && <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-4 rounded-sm" style={{ background: "#cde2fb" }} />{hdiLabel(meta.hdi_prob)}</span>}
        </div>
      </SectionHead>
      <AsyncView loading={<ChartSkeleton />} query={q} empty={<EmptyState title="Không có dữ liệu trong giai đoạn này" />} errorTitle="Không tải được biểu đồ">
        {(d) => (
          <>
            <FitChart points={d.points} unit={unit} />
            <span className="text-caption text-ink-secondary">Rê chuột để xem giá trị từng {step}.{d.coverage != null && <> {pct(d.coverage)} số {step} nằm trong dải {hdiLabel(meta.hdi_prob)}.</>}</span>
          </>
        )}
      </AsyncView>
    </section>
  );
}

function DecompSection({ fitId, period, meta }) {
  const [table, setTable] = useState(false);
  const q = useApi((o) => reportApi.decomposition({ ...o, params: { id: fitId }, query: { period, freq: "week" } }), [fitId, period], { isEmpty: (d) => d.weeks.length === 0 });
  const channels = meta.channels;
  const names = { base: "Nền (trend)", seasonality: "Mùa vụ", events: "Sự kiện", ...Object.fromEntries(channels.map((c) => [c.id, c.name])) };
  return (
    <section className="card flex flex-col gap-3">
      <SectionHead title="Phân rã doanh thu" hint="Trung vị posterior theo tuần, mở bảng để xem HDI từng thành phần" meta={meta}>
        <button type="button" className="btn btn-secondary btn-sm" aria-pressed={table} onClick={() => setTable((t) => !t)}>{table ? "Xem dạng biểu đồ" : "Xem dạng bảng"}</button>
      </SectionHead>
      <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-caption text-ink-secondary">
        {["base", "seasonality", "events"].map((id) => <span key={id} className="inline-flex items-center gap-1.5"><Swatch color={COMPONENT_COLORS[id]} />{names[id]}</span>)}
        {channels.map((c, i) => <span key={c.id} className="inline-flex items-center gap-1.5"><Swatch color={colorOf(i)} />{c.name}</span>)}
      </div>
      <AsyncView loading={<ChartSkeleton />} query={q} empty={<EmptyState title="Không có dữ liệu trong giai đoạn này" />} errorTitle="Không tải được phân rã">
        {(d) =>
          table ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] border-collapse">
                <thead><tr><th className="th">Thành phần</th><th className="th text-right">Tổng giai đoạn ({hdiLabel(meta.hdi_prob)})</th></tr></thead>
                <tbody>
                  {d.components.map((id) => (
                    <tr key={id}>
                      <td className="td">{names[id]}</td>
                      <td className="td text-right"><Uncertain value={d.totals[id]} digits={0} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <DecompChart data={d} channels={channels} names={names} />
          )
        }
      </AsyncView>
    </section>
  );
}

function verdict(r) {
  if (r.evidence === "insufficient") return null;
  if (r.mroi.hdi_high < 1) return "Đã bão hòa: đồng chi thêm mang về ít hơn 1 đồng doanh thu";
  if (r.mroi.mean > r.roi.mean * 1.1) return "Còn dư địa, có thể tăng";
  if (Math.abs(r.mroi.mean - 1) < 0.2) return "Đồng chi thêm mang về khoảng 1 đồng doanh thu, nên giữ mức";
  return r.mroi.mean > 1 ? "Đồng chi thêm vẫn mang về hơn 1 đồng doanh thu" : "Đồng chi thêm có thể mang về ít hơn 1 đồng doanh thu";
}

function RoiSection({ meta, roi, period, implausible }) {
  const axisMax = forestAxisMax((roi.data ?? []).map((r) => r.roi));
  return (
    <section className="card flex flex-col gap-3 px-0">
      <div className="px-6">
        <SectionHead
          title="ROI theo kênh"
          hint={`ROI = doanh thu tăng thêm nhờ kênh ÷ chi tiêu của kênh. ROI > 1 nghĩa là kênh mang về nhiều doanh thu hơn số đã chi. ${ROI_NOTE}`}
          meta={meta}
        />
        <div aria-label="Cách đọc biểu đồ" className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-caption text-ink-secondary">
          <span>Cách đọc:</span>
          <span>chấm = ROI trung bình, thanh = khoảng {hdiLabel(meta.hdi_prob)}</span>
          <span>vạch đứng = ROI 1 (doanh thu bằng chi tiêu)</span>
          <span>thanh sọc = không đủ bằng chứng</span>
        </div>
      </div>
      <AsyncView loading={<TableSkeleton rows={6} />} query={roi} empty={<EmptyState title="Không có kênh nào" />} errorTitle="Không tải được ROI">
        {(rows) => (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] border-collapse">
              <thead>
                <tr>
                  <th className="th pl-6">Kênh</th>
                  <th className="th">Diễn giải</th>
                  <th className="th"><span className="flex justify-between font-mono">{[0, 1, 2, 3, 4].map((k) => <span key={k}>{(k * axisMax) / 4}</span>)}</span></th>
                  <th className="th text-right" title="Xác suất posterior để ROI lớn hơn 1.">P(ROI &gt; 1)</th>
                  <th className="th text-right">Đóng góp doanh thu</th>
                  <th className="th pr-6">Kết luận</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const ins = r.evidence === "insufficient";
                  const tip = `${r.name}: mỗi 1 đồng chi mang về trung bình ${fmt(r.roi.mean)} đồng doanh thu. ${Math.round(meta.hdi_prob * 100)}% khả năng nằm trong khoảng ${fmt(r.roi.hdi_low)} đến ${fmt(r.roi.hdi_high)}. Xác suất ROI > 1 (doanh thu mang về lớn hơn chi tiêu): ${pct(r.p_gt_1)}.`;
                  return (
                    <tr key={r.id}>
                      <td className="td pl-6"><span className="flex items-center gap-2"><Swatch color={colorOf(r.index)} insufficient={ins} />{r.name}{r.group && <span className="text-caption text-ink-muted">(cột gộp)</span>}</span></td>
                      <td className="td">
                        <div className="text-data">1 → <strong className="font-mono font-semibold">{fmt(r.roi.mean)}</strong></div>
                        <div className="text-caption text-ink-muted">có thể từ {fmt(r.roi.hdi_low)} đến {fmt(r.roi.hdi_high)}</div>
                        <details className="text-caption text-ink-secondary"><summary className="cursor-pointer">Giải thích<span className="sr-only"> {r.name}</span></summary>{tip}</details>
                      </td>
                      <td className="td"><Forest value={r.roi} axisMax={axisMax} color={colorOf(r.index)} insufficient={ins} label={tip} /></td>
                      <td className="td text-right font-mono">{pct(r.p_gt_1)}</td>
                      <td className="td text-right"><Uncertain value={r.contribution_pct} digits={1} suffix="%" /></td>
                      <td className="td pr-6 text-label">
                        {implausible ? <span className="text-critical-text">Cần fit lại trước khi kết luận</span> : ins ? <Evidence row={r} /> : r.roi.hdi_low > 1 ? <span className="text-good-text">Thu về nhiều hơn chi</span> : r.p_gt_1 >= 0.9 ? <span className="text-good-text">Nhiều khả năng thu về nhiều hơn chi</span> : <span className="text-warning-text">Chưa chắc thu về nhiều hơn chi</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </AsyncView>
      <p className="m-0 px-6 text-caption text-ink-muted">
        “Không đủ bằng chứng” = khoảng {hdiLabel(meta.hdi_prob)} chứa 1 và P(ROI&gt;1) trong 10–90%: dữ liệu chưa đủ để kết luận. Đóng góp = % doanh thu giai đoạn.
        {period !== "all" && " ROI và P(ROI > 1) tính trên cả giai đoạn huấn luyện; bộ lọc Giai đoạn chỉ đổi cột Đóng góp."}
      </p>
    </section>
  );
}

function MroiSection({ fitId, period, meta, implausible }) {
  const curves = useApi((o) => reportApi.responseCurves({ ...o, params: { id: fitId }, query: { period } }), [fitId, period], { isEmpty: (d) => d.length === 0 });
  const axisMax = forestAxisMax((curves.data ?? []).flatMap((c) => [c.roi, c.mroi]));
  return (
    <section className="card flex flex-col gap-4">
      <SectionHead
        title="ROI biên: doanh thu từ đồng chi thêm"
        hint={`ROI trung bình cho biết kênh đã hiệu quả thế nào; ROI biên cho biết đồng tiếp theo còn hiệu quả không. ROI biên < 1: đồng chi thêm mang về ít hơn 1 đồng doanh thu, kể cả khi ROI trung bình cao.${period !== "all" ? " Phần này tính trên cả giai đoạn huấn luyện, không đổi theo bộ lọc Giai đoạn." : ""}`}
        meta={meta}
      />
      <AsyncView loading={<ChartSkeleton />} query={curves} empty={<EmptyState title="Không có kênh nào" />} errorTitle="Không tải được đường phản hồi">
        {(list) => (
          <>
            <div className="flex flex-col gap-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-caption text-ink-secondary">
                <span className="text-label text-ink">ROI trung bình so với ROI biên, theo kênh</span>
                <span className="flex flex-wrap gap-4">
                  <span className="inline-flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-full bg-ink-muted" />ROI trung bình (xám)</span>
                  <span className="inline-flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-full bg-brand" />ROI biên (màu kênh)</span>
                  <span>thanh = {hdiLabel(meta.hdi_prob)}, vạch đứng = 1, trục 0–{axisMax}</span>
                </span>
              </div>
              {list.map((c) => {
                const ins = c.evidence === "insufficient";
                const v = verdict(c);
                return (
                  <div key={c.id} className="grid grid-cols-[170px_minmax(220px,1fr)_220px] items-center gap-3 border-t border-line py-2 max-md:grid-cols-1">
                    <span className="flex items-center gap-2 text-body"><Swatch color={colorOf(c.index)} insufficient={ins} />{c.name}</span>
                    <div className="flex flex-col gap-0.5">
                      <Forest value={c.roi} axisMax={axisMax} color="#869490" label={`ROI trung bình ${fmt(c.roi.mean)} (${fmt(c.roi.hdi_low)}–${fmt(c.roi.hdi_high)})`} />
                      <Forest value={c.mroi} axisMax={axisMax} color={colorOf(c.index)} insufficient={ins} label={`ROI biên ${fmt(c.mroi.mean)} (${fmt(c.mroi.hdi_low)}–${fmt(c.mroi.hdi_high)})`} />
                    </div>
                    <span className="flex flex-col text-data">
                      <span className="font-mono">{fmt(c.roi.mean)} → <strong className="font-semibold">{fmt(c.mroi.mean)}</strong></span>
                      {implausible ? <span className="text-caption text-critical-text">Cần fit lại trước khi kết luận</span> : ins ? <Evidence row={c} /> : <span className="text-caption text-ink-secondary">{v}</span>}
                    </span>
                  </div>
                );
              })}
            </div>

            <div className="flex flex-col gap-2 border-t border-line pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-label">Đường phản hồi: ROI biên là độ dốc tại mức chi hiện tại</span>
                <span className="flex flex-wrap gap-4 text-caption text-ink-secondary">
                  <span>┄ từ gốc đến điểm hiện tại: độ dốc = ROI trung bình</span>
                  <span>━ tiếp tuyến: độ dốc = ROI biên</span>
                  <span>◯ mức chi hiện tại</span>
                </span>
              </div>
              <span className="text-caption text-ink-muted">Trục ngang: chi tiêu / ngày, trục dọc: doanh thu tăng thêm / ngày, dải màu = {hdiLabel(meta.hdi_prob)}.</span>
              <div className="grid grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-3">
                {list.map((c) => (
                  <div key={c.id} className="flex flex-col gap-1.5 rounded-md border border-line p-3">
                    <span className="flex flex-wrap items-center gap-2 text-label"><Swatch color={colorOf(c.index)} insufficient={c.evidence === "insufficient"} />{c.name}{c.evidence === "insufficient" && <Evidence row={c} />}</span>
                    <ResponseCurve rc={c} color={colorOf(c.index)} />
                    <div className="grid grid-cols-[auto_1fr] gap-x-3 text-caption">
                      <span className="text-ink-secondary">ROI trung bình</span><span className="font-mono">{fmt(c.roi.mean)}</span>
                      <span className="text-ink-secondary">ROI biên</span><span className="font-mono">{fmt(c.mroi.mean)} <span className="text-ink-muted">({fmt(c.mroi.hdi_low)} – {fmt(c.mroi.hdi_high)})</span></span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </AsyncView>
    </section>
  );
}

export default function ResultsTab({ fitId, period, meta }) {
  const roi = useApi((o) => reportApi.roi({ ...o, params: { id: fitId }, query: { period } }), [fitId, period], { isEmpty: (d) => d.length === 0 });
  const summary = useApi((o) => reportApi.summary({ ...o, params: { id: fitId }, query: { period } }), [fitId, period], { isEmpty: () => false });
  const implausible = isImplausible(summary.data);
  return (
    <>
      <Summary q={summary} meta={meta} />
      <FitSection fitId={fitId} period={period} meta={meta} />
      <DecompSection fitId={fitId} period={period} meta={meta} />
      <RoiSection meta={meta} roi={roi} period={period} implausible={implausible} />
      <MroiSection fitId={fitId} period={period} meta={meta} implausible={implausible} />
      <p className="m-0 text-caption text-ink-muted">{apiMockMode === "on" ? "Số liệu minh hoạ từ bản giả lập. " : ""}Mọi con số kết quả kèm {hdiLabel(meta.hdi_prob)}.</p>
    </>
  );
}
