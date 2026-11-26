import { formatNumber } from "../../lib/format.js";
const ROLE_LABELS = { date: "Ngày", revenue: "Doanh thu", discount: "Giảm giá" };

export const SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"];

function rowStatus({ kind, column, columns, usedBy, optional }) {
  if (!column) {
    return optional ? { tone: "warn", text: "— Không dùng" } : { tone: "bad", text: "Chưa gán" };
  }
  const meta = columns.find((c) => c.name === column);
  if (!meta) return { tone: "bad", text: "Cột không có trong tệp" };
  if (usedBy) return { tone: "bad", text: `Trùng với “${usedBy}”` };
  if (kind === "date") return meta.dtype === "date" ? { tone: "ok", text: "Ngày hợp lệ" } : { tone: "bad", text: "Không phải ngày" };
  return meta.dtype === "number" ? { tone: "ok", text: "Số" } : { tone: "bad", text: "Không phải số" };
}

const TONE = { ok: "text-good-text", warn: "text-warning-text", bad: "text-critical-text" };

const sharePct = (share) => `${formatNumber(share * 100, { min: 2 })}%`;

function ColumnSelect({ id, label, value, columns, onChange, empty }) {
  return (
    <>
      <label className="sr-only" htmlFor={id}>{label}</label>
      <select id={id} className={`field ${value ? "" : "text-ink-muted"}`} value={value || ""} onChange={(e) => onChange(e.target.value || null)}>
        <option value="">{empty}</option>
        {columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
      </select>
    </>
  );
}

function Group({ children }) {
  return (
    <tr>
      <td colSpan={4} className="border-t border-line bg-surface-page px-5 py-2 text-caption font-semibold text-ink-secondary">{children}</td>
    </tr>
  );
}

export function mappingProblems(draft, columns) {
  const owners = new Map();
  const claim = (col, label) => col && !owners.has(col) && owners.set(col, label);
  const revenueLabel = draft.discount ? "Doanh thu gộp (trước giảm giá)" : ROLE_LABELS.revenue;
  claim(draft.date, ROLE_LABELS.date);
  claim(draft.revenue, revenueLabel);
  claim(draft.discount, ROLE_LABELS.discount);
  draft.channels.forEach((c) => claim(c.column, c.name || "Kênh chưa đặt tên"));
  const usedBy = (col, label) => (col && owners.get(col) !== label ? owners.get(col) : null);
  const list = [
    { id: "map-date", kind: "date", label: ROLE_LABELS.date, column: draft.date, required: true },
    { id: "map-revenue", kind: "revenue", label: revenueLabel, column: draft.revenue, required: true },
    { id: "map-discount", kind: "discount", label: ROLE_LABELS.discount, column: draft.discount, required: false },
    ...draft.channels.map((c) => ({ id: `col-${c.id}`, kind: "channel", label: c.name || "Kênh chưa đặt tên", column: c.column, required: false, partOfChannels: true })),
  ];
  const out = [];
  for (const r of list) {
    const st = rowStatus({ kind: r.kind, column: r.column, columns, usedBy: usedBy(r.column, r.label), optional: !r.required });
    if (st.tone === "bad" && !(r.partOfChannels && !r.column)) out.push({ id: r.id, label: r.label, text: st.text });
  }
  return out;
}

export default function MappingTable({ draft, columns, onChange, lowSpend = new Map() }) {
  const sample = (name) => columns.find((c) => c.name === name)?.sample ?? "—";
  const owners = new Map();
  const claim = (col, label) => col && (owners.has(col) ? null : owners.set(col, label));
  const revenueLabel = draft.discount ? "Doanh thu gộp (trước giảm giá)" : ROLE_LABELS.revenue;
  claim(draft.date, ROLE_LABELS.date);
  claim(draft.revenue, revenueLabel);
  claim(draft.discount, ROLE_LABELS.discount);
  draft.channels.forEach((c) => claim(c.column, c.name || "Kênh chưa đặt tên"));
  const usedBy = (col, label) => (col && owners.get(col) !== label ? owners.get(col) : null);

  const bad = new Set(mappingProblems(draft, columns).map((p) => p.id));
  const required = [draft.date && !bad.has("map-date"), draft.revenue && !bad.has("map-revenue"), draft.channels.some((c) => c.column && !bad.has(`col-${c.id}`))].filter(Boolean).length;
  const set = (patch) => onChange({ ...draft, ...patch });
  const setChannel = (id, patch) => set({ channels: draft.channels.map((c) => (c.id === id ? { ...c, ...patch } : c)) });

  function row({ kind, label, required: req, value, onPick, swatch, empty = "— Không có cột phù hợp —" }) {
    const st = rowStatus({ kind, column: value, columns, usedBy: usedBy(value, label), optional: !req });
    const id = `map-${kind}`;
    return (
      <tr key={id}>
        <td className="td pl-5">
          {swatch}
          {label} {req && <span className="text-critical-text" aria-label="bắt buộc">*</span>}
        </td>
        <td className="td">
          <ColumnSelect id={id} label={`Cột cho ${label}`} value={value} columns={columns} onChange={onPick} empty={empty} />
        </td>
        <td className="td font-mono text-ink-secondary">{value ? sample(value) : "—"}</td>
        <td className={`td pr-5 text-label ${TONE[st.tone]}`}>{st.text}</td>
      </tr>
    );
  }

  return (
    <section className="card flex min-w-0 flex-[999_1_540px] flex-col p-0">
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-4">
        <h2 className="m-0 text-section-title">Vai trò → cột</h2>
        <span className="text-caption text-ink-secondary">{required} / 3 vai trò bắt buộc đã gán</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[600px] border-collapse">
          <thead>
            <tr>
              <th className="th w-[200px] pl-5">Vai trò</th>
              <th className="th">Cột trong tệp</th>
              <th className="th">Giá trị mẫu</th>
              <th className="th pr-5">Trạng thái</th>
            </tr>
          </thead>
          <tbody>
            <Group>Thời gian</Group>
            {row({ kind: "date", label: ROLE_LABELS.date, required: true, value: draft.date, onPick: (v) => set({ date: v }) })}
            <Group>Biến mục tiêu</Group>
            {row({ kind: "revenue", label: revenueLabel, required: true, value: draft.revenue, onPick: (v) => set({ revenue: v }) })}
            {row({ kind: "discount", label: ROLE_LABELS.discount, required: false, value: draft.discount, onPick: (v) => set({ discount: v }), empty: "— Không có (không bắt buộc) —" })}
            <Group>Chi tiêu theo kênh (ít nhất 1)</Group>
            {draft.channels.map((ch, i) => {
              const st = rowStatus({ kind: "channel", column: ch.column, columns, usedBy: usedBy(ch.column, ch.name || "Kênh chưa đặt tên") });
              const lowShare = ch.column ? lowSpend.get(ch.column) : undefined;
              return (
                <tr key={ch.id}>
                  <td className="td pl-5">
                    <div className="flex items-center gap-2">
                      <span aria-hidden="true" className="inline-block h-2.5 w-2.5 flex-none rounded-sm" style={{ background: SERIES_COLORS[i % SERIES_COLORS.length] }} />
                      <label className="sr-only" htmlFor={`name-${ch.id}`}>Tên kênh {i + 1}</label>
                      <input id={`name-${ch.id}`} className="field min-h-[36px]" placeholder="Tên kênh" value={ch.name} onChange={(e) => setChannel(ch.id, { name: e.target.value })} />
                    </div>
                  </td>
                  <td className="td">
                    <ColumnSelect id={`col-${ch.id}`} label={`Cột cho ${ch.name || `kênh ${i + 1}`}`} value={ch.column} columns={columns} onChange={(v) => setChannel(ch.id, { column: v })} empty="— Chọn cột chi tiêu —" />
                  </td>
                  <td className="td font-mono text-ink-secondary">{ch.column ? sample(ch.column) : "—"}</td>
                  <td className={`td pr-5 text-label ${TONE[st.tone]}`}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex flex-col gap-0.5">
                        <span>{st.text}</span>
                        {lowShare !== undefined && (
                          <span className="text-caption font-normal text-warning-text">
                            Chỉ chiếm {sharePct(lowShare)} tổng chi (dưới 0,1%), quá nhỏ để mô hình ước lượng và sẽ bị bỏ khi huấn luyện.
                          </span>
                        )}
                      </span>
                      <button type="button" className="btn-icon h-8 w-8" aria-label={`Bỏ kênh ${ch.name || i + 1}`} onClick={() => set({ channels: draft.channels.filter((c) => c.id !== ch.id) })}>✕</button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 pb-4 pt-3">
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => set({ channels: [...draft.channels, { id: `ch${Date.now()}`, name: "", column: null }] })}
        >
          + Thêm kênh chi tiêu
        </button>
        <span className="text-caption text-ink-muted">Ô chi tiêu trống được xử lý ở bước Chất lượng dữ liệu</span>
      </div>
    </section>
  );
}
