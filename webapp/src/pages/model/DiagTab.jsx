import HelpTip from "../../components/ui/HelpTip.jsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { AsyncView, EmptyState } from "../../components/ui/AsyncState.jsx";
import { modelApi } from "../../api/model.js";
import { stepPath } from "../../components/layout/routes.js";
import { useApi } from "../../hooks/useApi.js";
import { formatNumber } from "../../lib/format.js";

const fmt = (n, d = 0) => formatNumber(Number(n), { min: d, max: d });

function Metric({ label, help, value, ok, rule }) {
  return (
    <div className="card flex flex-col gap-1.5 p-5">
      <span className="flex items-center gap-1.5 text-caption text-ink-secondary">
        {label}
        <HelpTip text={help} label={label} />
      </span>
      <span className="font-mono text-metric">{value}</span>
      <span className={`text-label ${ok ? "text-good-text" : "text-critical-text"}`}>{ok ? "Đạt" : "Không đạt"}, {rule}</span>
    </div>
  );
}

function DiagBody({ projectId, d, onAcknowledged }) {
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const s = d.summary;
  const unlocked = s.passed || d.acknowledged_unreliable;
  const rows = all ? d.parameters : d.parameters.slice(0, 8);

  async function acknowledge() {
    setBusy(true);
    setError("");
    try {
      await modelApi.acknowledge({ params: { id: d.fit_id } });
      onAcknowledged();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className={`card flex flex-wrap items-center justify-between gap-3 ${s.passed ? "" : "border-warning-text bg-warning-bg"}`}>
        <div className="flex flex-col gap-1">
          <span className="text-section-title">
            {s.passed ? "Lần fit #" + d.number + " đạt mọi ngưỡng chẩn đoán" : "Lần fit #" + d.number + " không đạt một số ngưỡng chẩn đoán"}
          </span>
          <span className="max-w-[640px] text-caption text-ink-secondary">
            {s.passed
              ? "Kết quả được mở khóa ở bước Báo cáo."
              : d.acknowledged_unreliable
                ? "Bạn đã chọn vẫn xem kết quả. Mọi khối trong báo cáo sẽ gắn nhãn “chưa đáng tin”."
                : "Kết quả bị khóa vì mô hình chưa hội tụ đủ tin cậy. Bạn có thể chỉnh cấu hình và fit lại, hoặc vẫn xem kết quả kèm nhãn “chưa đáng tin”."}
          </span>
          {error && <span role="alert" className="text-caption text-critical-text">{error}</span>}
        </div>
        <div className="flex flex-wrap gap-2">
          {!unlocked && (
            <>
              <Link to="?tab=confirm" className="btn btn-secondary">Chỉnh cấu hình</Link>
              <button type="button" className="btn btn-secondary" disabled={busy} onClick={acknowledge}>Vẫn xem, gắn nhãn chưa đáng tin</button>
            </>
          )}
          {unlocked && <Link to={`/projects/${projectId}/${stepPath("reporting")}`} className="btn btn-primary">Xem kết quả</Link>}
        </div>
      </section>

      <section aria-label="Chỉ số hội tụ" className="readout grid-cols-[repeat(auto-fit,minmax(240px,1fr))]">
        <Metric label="R-hat lớn nhất" help="So sánh các chuỗi MCMC; gần 1 nghĩa là các chuỗi đã hội tụ về cùng phân phối." value={fmt(s.rhat.value, 3)} ok={s.rhat.passed} rule={`ngưỡng < ${fmt(s.rhat.threshold, 2)}`} />
        <Metric label="ESS nhỏ nhất" help="Số mẫu hiệu dụng: lượng mẫu độc lập tương đương. Ít quá thì ước lượng HDI kém ổn định." value={fmt(s.ess.value)} ok={s.ess.passed} rule={`ngưỡng ≥ ${fmt(s.ess.threshold)}`} />
        <Metric label="Divergence" help="Số lần bộ lấy mẫu gặp vùng hình học khó; khác 0 nghĩa là posterior có thể bị lệch." value={fmt(s.divergences.value)} ok={s.divergences.passed} rule={`ngưỡng ${fmt(s.divergences.threshold)}`} />
      </section>

      <section className="card flex flex-col gap-3 px-0">
        <div className="flex flex-col gap-1 px-6">
          <h2 className="m-0 text-section-title">Hội tụ của sampler theo tham số <span className="text-caption font-normal text-ink-muted">dành cho analyst</span></h2>
          <span className="text-caption text-ink-secondary">Sắp xếp theo ESS tăng dần, hiển thị {rows.length} / {d.parameters.length}</span>
          <p className="m-0 max-w-[760px] text-caption text-ink-secondary">
            Bảng này không nói kênh nào hiệu quả. Nó kiểm tra quá trình lấy mẫu MCMC có đáng tin cho từng tham số không. “Đạt” = R-hat &lt; {fmt(s.rhat.threshold, 2)} và cả hai ESS ≥ {fmt(s.ess.threshold)}. ROI, đóng góp và các kết quả kinh doanh nằm ở bước Báo cáo.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] border-collapse">
            <thead>
              <tr><th className="th pl-6">Tham số</th><th className="th text-right">R-hat</th><th className="th text-right">ESS bulk</th><th className="th text-right">ESS tail</th><th className="th pr-6">Hội tụ</th></tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.name}>
                  <td className="td pl-6">{p.name}</td>
                  <td className="td text-right font-mono">{fmt(p.rhat, 3)}</td>
                  <td className="td text-right font-mono">{fmt(p.ess_bulk)}</td>
                  <td className="td text-right font-mono">{fmt(p.ess_tail)}</td>
                  <td className={`td pr-6 text-label ${p.passed ? "text-good-text" : "text-critical-text"}`}>{p.passed ? "Đạt" : "Không đạt"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {d.parameters.length > 8 && (
          <div className="px-6">
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAll((v) => !v)}>{all ? "Chỉ hiện 8 tham số đầu" : `Xem tất cả ${d.parameters.length} tham số`}</button>
          </div>
        )}
      </section>
    </>
  );
}

export default function DiagTab({ projectId, fitId, version, onAcknowledged }) {
  const q = useApi((o) => modelApi.diagnostics({ ...o, params: { id: fitId } }), [fitId, version], { enabled: !!fitId, isEmpty: () => false });
  if (!fitId) {
    return (
      <section className="card">
        <EmptyState title="Chưa có kết quả chẩn đoán" description="Chẩn đoán xuất hiện sau khi một lần fit hoàn tất." action={<Link to="?tab=confirm" className="btn btn-primary">Về Xác nhận cấu hình</Link>} />
      </section>
    );
  }
  return (
    <AsyncView query={q} errorTitle="Không tải được chẩn đoán">
      {(d) => <DiagBody projectId={projectId} d={d} onAcknowledged={onAcknowledged} />}
    </AsyncView>
  );
}
