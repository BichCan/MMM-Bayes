import { icons } from "../../components/layout/Icons.jsx";
import { useEffect, useState } from "react";
import { AsyncView, EmptyState, TableSkeleton } from "../../components/ui/AsyncState.jsx";
import { apiMockMode } from "../../api/client.js";
import { qualityApi } from "../../api/quality.js";
import ConfirmDialog from "../../components/ui/ConfirmDialog.jsx";
import { formatNumber, formatTime } from "../../lib/format.js";

const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const pct = (r) => `${(r * 100).toFixed(1).replace(".", ",")}%`;
const num = (v) => (v == null ? "—" : formatNumber(Number(v), { max: 2 }));

function Section({ title, aside, hint, children }) {
  return (
    <section className="card flex flex-col gap-3 px-6 py-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-0.5">
          <h2 className="m-0 text-section-title">{title}</h2>
          {hint && <span className="text-caption text-ink-secondary">{hint}</span>}
        </div>
        {aside}
      </div>
      {children}
    </section>
  );
}

function EditTableButton({ onClick }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
      <span className="text-caption text-ink-secondary">Muốn tự sửa từng ô thay vì dùng nút xử lý nhanh? Mở bảng dữ liệu; thay đổi chỉ ghi khi bạn bấm “Lưu thay đổi”.</span>
      <button type="button" className="btn btn-secondary" onClick={onClick}>Sửa trong bảng dữ liệu</button>
    </div>
  );
}

function useAct(projectId, onDone) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);
  const [ask, setAsk] = useState(null);
  async function run(body, { confirm } = {}) {
    if (confirm) {
      setAsk({ body, text: confirm });
      return null;
    }
    return exec(body);
  }
  async function exec(body) {
    setAsk(null);
    setBusy(true);
    setError("");
    setNotice(null);
    try {
      const r = await qualityApi.act({ params: { id: projectId }, body });
      setNotice({ text: r?.summary ? `Đã áp dụng: ${r.summary}.` : "Đã áp dụng.", actionId: r?.action_id });
      onDone();
      return r;
    } catch (err) {
      setError(err.message);
      return null;
    } finally {
      setBusy(false);
    }
  }
  async function undoLast() {
    setBusy(true);
    setError("");
    try {
      await qualityApi.undo({ params: { id: projectId, aid: notice.actionId } });
      setNotice({ text: "Đã hoàn tác thao tác vừa áp dụng." });
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  const noticeView = notice && (
    <p role="status" className="m-0 flex flex-wrap items-center gap-3 text-data text-good-text">
      <span>{notice.text}</span>
      {notice.actionId != null && (
        <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={undoLast}>Hoàn tác</button>
      )}
    </p>
  );
  const dialog = (
    <ConfirmDialog open={!!ask} title="Xác nhận xóa dữ liệu" confirmLabel="Xóa" onConfirm={() => exec(ask.body)} onCancel={() => setAsk(null)}>
      {ask?.text}
    </ConfirmDialog>
  );
  return { busy, error, noticeView, run, dialog };
}

export function StructuralSection({ projectId, query, onChanged, onEdit }) {
  const { busy, error, noticeView, run, dialog } = useAct(projectId, onChanged);
  const items = query.data ?? [];
  return (
    <Section
      title={`Lỗi cấu trúc cần sửa trước khi fit${query.data ? ` (${items.length} dòng)` : ""}`}
      aside={items.length ? <span className="text-caption text-critical-text">Chặn fit cho đến khi sửa xong, hệ thống không tự sửa</span> : <span className="text-caption text-good-text">Không còn lỗi cấu trúc</span>}
    >
      {error && <p role="alert" className="m-0 text-data text-critical-text">{error}</p>}
      {noticeView}
      {dialog}
      <AsyncView loading={<TableSkeleton rows={3} />} query={query} empty={<p className="m-0 text-label text-good-text">Không có lỗi cấu trúc.</p>} errorTitle="Không tải được lỗi cấu trúc">
        {() => (
          <div className="-mx-6 overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse">
              <thead>
                <tr>
                  <th className="th pl-6">Lỗi</th>
                  <th className="th">Vị trí</th>
                  <th className="th">Gợi ý</th>
                  <th className="th pr-6">Xử lý</th>
                </tr>
              </thead>
              <tbody>
                {items.map((i) => {
                  const dup = i.kind === "duplicate";
                  return (
                    <tr key={`${i.kind}-${i.date}-${i.col ?? ""}`}>
                      <td className="td pl-6 text-label text-critical-text">{dup ? "Ngày trùng" : "Chi tiêu âm"}</td>
                      <td className="td font-mono">{dup ? `${dmy(i.date)}, ${i.count} dòng` : `${i.label}, ${dmy(i.date)}`}</td>
                      <td className="td text-caption text-ink-secondary">{dup ? "Mỗi ngày chỉ được một dòng" : "Thường do hoàn tiền quảng cáo"}</td>
                      <td className="td whitespace-nowrap pr-6">
                        <div className="flex flex-wrap gap-2">
                          {dup ? (
                            <>
                              <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => run({ type: "merge_duplicates", dates: [i.date] })}>Cộng gộp</button>
                              <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => run({ type: "keep_first", dates: [i.date] }, { confirm: `Xóa các dòng trùng ngày ${dmy(i.date)} và chỉ giữ dòng đầu tiên? Có thể hoàn tác ở “Lịch sử xử lý”.` })}>Xóa, giữ dòng đầu</button>
                            </>
                          ) : (
                            <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => run({ type: "set_value", value: 0, cells: [{ row_id: i.row_id, col: i.col }] })}>Đặt về 0</button>
                          )}
                          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onEdit(dup ? i.row_ids[0] : i.row_id)}>Sửa</button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </AsyncView>
    </Section>
  );
}

const REL = {
  ok: { icon: icons.check, cls: "text-good-text" },
  warn: { icon: icons.warning, cls: "text-warning-text" },
  na: { icon: icons.draft, cls: "text-ink-muted" },
};

export function ReliabilitySection({ query, onEdit }) {
  return (
    <Section
      title={<>Cảnh báo độ tin cậy <span className="text-caption font-normal text-ink-muted">không chặn fit</span></>}
      hint="Không đạt thì vẫn fit được, nhưng kết quả kém tin cậy hơn và được gắn nhãn trong báo cáo"
    >
      <AsyncView query={query} errorTitle="Không tải được cảnh báo độ tin cậy">
        {(items) => (
          <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-3">
            {items.map((c) => {
              const s = REL[c.status];
              return (
                <div key={c.id} className="flex gap-2.5 rounded-md border border-line p-3">
                  <span className={`inline-flex text-label ${s.cls}`} aria-hidden="true">{s.icon}</span>
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-data">{c.label}</span>
                    <span className="font-mono text-body font-semibold">{c.value}</span>
                    <span className="text-caption text-ink-muted">{c.note}</span>
                    {c.fix && <button type="button" className="mt-1 w-fit border-0 bg-transparent p-0 text-left text-caption text-brand underline" onClick={() => onEdit(c.fix.focus)}>{c.fix.label}</button>}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </AsyncView>
      <span className="text-caption text-ink-muted">
        Quy tắc doanh thu ≤ 0: chưa ánh xạ cột giảm giá nên mọi ngày doanh thu ≤ 0 đều bị cảnh báo. Biến động doanh thu (ngày gai, đổi chế độ) xử lý ở bước 3.
      </span>
    </Section>
  );
}

const FILL = [
  ["fill_zero", "Điền 0"],
  ["fill_mean", "Điền trung bình"],
  ["fill_median", "Điền trung vị"],
  ["interpolate", "Nội suy tuyến tính"],
  ["keep", "Giữ trống"],
];

export function MissingSection({ projectId, query, onChanged, onEdit }) {
  const [picked, setPicked] = useState([]);
  const [pending, setPending] = useState(null);
  const [preview, setPreview] = useState(null);
  const { busy, error, noticeView, run, dialog } = useAct(projectId, () => {
    setPicked([]);
    setPending(null);
    onChanged();
  });
  const rows = query.data ?? [];
  const cols = picked.filter((k) => k !== "__dates__");
  const datesPicked = picked.includes("__dates__");

  useEffect(() => {
    setPreview(null);
    if (!pending || (!cols.length && pending !== "fill_missing_dates")) return;
    qualityApi
      .act({ params: { id: projectId }, body: { type: pending, columns: cols, dry_run: true } })
      .then(setPreview)
      .catch((e) => setPreview({ error: e.message }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending, picked.join()]);

  const toggle = (key) => setPicked((p) => (p.includes(key) ? p.filter((k) => k !== key) : [...p, key]));

  return (
    <Section
      title="Giá trị thiếu"
      hint="Chọn cột rồi dùng nút xử lý nhanh bên dưới. Chi tiêu trống mặc định gợi ý “Điền 0” (không chi)."
      aside={query.data?.length ? <span className="text-caption text-warning-text">{rows.filter((r) => r.kind !== "dates").length} cột có ô thiếu{rows.some((r) => r.kind === "dates") ? ", có ngày bị thiếu" : ""}</span> : null}
    >
      <AsyncView loading={<TableSkeleton rows={4} />} query={query} empty={<p className="m-0 text-label text-good-text">Không có giá trị thiếu.</p>} errorTitle="Không tải được giá trị thiếu">
        {() => (
          <div className="-mx-6 overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse">
              <thead>
                <tr>
                  <th className="th w-10 pl-6"><span className="sr-only">Chọn</span></th>
                  <th className="th">Cột</th>
                  <th className="th text-right">Ô thiếu</th>
                  <th className="th text-right">Tỷ lệ</th>
                  <th className="th">Khoảng dài nhất</th>
                  <th className="th">Gợi ý</th>
                  <th className="th pr-6">Đã xử lý</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((m) => (
                  <tr key={m.key} className={picked.includes(m.key) ? "bg-brand-tint/40" : ""}>
                    <td className="td pl-6">
                      <label className="sr-only" htmlFor={`miss-${m.key}`}>Chọn {m.label}</label>
                      <input id={`miss-${m.key}`} type="checkbox" className="m-0 h-4 w-4 accent-brand" checked={picked.includes(m.key)} onChange={() => toggle(m.key)} />
                    </td>
                    <td className="td">{m.label} <span className="text-caption text-ink-muted">{{ spend: "chi tiêu", revenue: "doanh thu", dates: "cả dòng" }[m.kind]}</span></td>
                    <td className="td text-right font-mono">{m.count}</td>
                    <td className="td text-right font-mono">{pct(m.ratio)}</td>
                    <td className="td font-mono text-data">{m.longest}</td>
                    <td className="td">{{ fill_zero: "Điền 0", interpolate: "Nội suy", fill_missing_dates: "Thêm ngày, nội suy doanh thu" }[m.suggestion]} {m.hint && <span className="text-caption text-ink-muted">{m.hint}</span>}</td>
                    <td className="td pr-6 text-caption text-ink-muted">{m.handled ? "Có" : "Chưa"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AsyncView>

      {picked.length > 0 && (
        <>
          <div role="toolbar" aria-label={`Xử lý nhanh cho ${picked.length} cột đã chọn`} className="flex flex-wrap items-center gap-2 rounded-md bg-surface-sunken px-3 py-2">
            <span className="text-label">Đã chọn {picked.length} cột</span>
            {datesPicked ? (
              <button type="button" className={`btn btn-sm ${pending === "fill_missing_dates" ? "btn-primary" : "btn-secondary"}`} onClick={() => setPending("fill_missing_dates")}>Thêm ngày bị thiếu</button>
            ) : (
              FILL.map(([type, text]) => (
                <button key={type} type="button" className={`btn btn-sm ${pending === type ? "btn-primary" : "btn-secondary"}`} onClick={() => setPending(type)}>{text}</button>
              ))
            )}
          </div>
          {pending && (
            <div className="flex flex-wrap items-center gap-3 rounded-md border border-line p-3 text-data">
              <span className="min-w-0 flex-1">
                <strong className="font-semibold">Xem trước:</strong>{" "}
                {preview?.error ? <span className="text-critical-text">{preview.error}</span> : preview ? `${preview.summary}.` : "đang tính…"}
              </span>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setPicked([]); setPending(null); }}>Bỏ chọn</button>
              <button type="button" className="btn btn-primary btn-sm" disabled={busy || !preview || preview.error} onClick={() => run({ type: pending, columns: cols })}>Áp dụng</button>
            </div>
          )}
        </>
      )}
      {error && <p role="alert" className="m-0 text-data text-critical-text">{error}</p>}
      {noticeView}
      {dialog}
      <EditTableButton onClick={() => onEdit(null, "missing")} />
    </Section>
  );
}

export function OutliersSection({ projectId, query, method, k, onParams, onChanged, onEdit }) {
  const [picked, setPicked] = useState([]);
  const { busy, error, noticeView, run, dialog } = useAct(projectId, () => {
    setPicked([]);
    onChanged();
  });
  const rows = query.data ?? [];
  const key = (o) => `${o.row_id}:${o.col}`;
  const chosen = rows.filter((o) => picked.includes(key(o)));
  const send = (type, extra = {}, confirm) => run({ type, cells: chosen.map((o) => ({ row_id: o.row_id, col: o.col })), outliers: chosen, ...extra }, { confirm });

  return (
    <Section
      title="Ngoại lai"
      hint={query.data ? `${rows.length} giá trị bị đánh dấu, cột chi tiêu và doanh thu ≤ 0. Gai doanh thu dương được chuyển sang bước 3.` : undefined}
      aside={
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="om" className="text-label">Cách phát hiện</label>
            <select id="om" className="field w-auto" value={method} onChange={(e) => onParams({ method: e.target.value, k: e.target.value === "mad" ? 5 : 3 })}>
              <option value="iqr">IQR × k, cửa sổ 28 ngày</option>
              <option value="mad">Z-score theo trung vị (MAD)</option>
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="ok" className="text-label">k</label>
            <input id="ok" inputMode="decimal" className="field w-20 font-mono" value={k} onChange={(e) => onParams({ method, k: e.target.value })} />
          </div>
        </div>
      }
    >
      <AsyncView loading={<TableSkeleton rows={4} />} query={query} empty={<p className="m-0 text-label text-good-text">Không có ngoại lai theo cách phát hiện đang chọn.</p>} errorTitle="Không tải được ngoại lai">
        {() => (
          <div className="-mx-6 overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse">
              <thead>
                <tr>
                  <th className="th w-10 pl-6">
                    <label className="sr-only" htmlFor="out-all">Chọn tất cả</label>
                    <input id="out-all" type="checkbox" className="m-0 h-4 w-4 accent-brand" checked={rows.length > 0 && picked.length === rows.length} onChange={(e) => setPicked(e.target.checked ? rows.map(key) : [])} />
                  </th>
                  <th className="th">Ngày</th>
                  <th className="th">Cột</th>
                  <th className="th text-right">Giá trị</th>
                  <th className="th text-right">Mức thường (trung vị 28 ngày)</th>
                  <th className="th text-right">Gấp</th>
                  <th className="th pr-6">Gợi ý</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((o) => (
                  <tr key={key(o)} className={picked.includes(key(o)) ? "bg-brand-tint/40" : ""}>
                    <td className="td pl-6">
                      <label className="sr-only" htmlFor={`out-${key(o)}`}>Chọn {o.label} {dmy(o.date)}</label>
                      <input id={`out-${key(o)}`} type="checkbox" className="m-0 h-4 w-4 accent-brand" checked={picked.includes(key(o))} onChange={() => setPicked((p) => (p.includes(key(o)) ? p.filter((x) => x !== key(o)) : [...p, key(o)]))} />
                    </td>
                    <td className="td font-mono">{dmy(o.date)}</td>
                    <td className="td">{o.label}</td>
                    <td className={`td text-right font-mono ${o.value < 0 ? "text-critical-text" : ""}`}>{num(o.value)}</td>
                    <td className="td text-right font-mono">{num(o.typical)}</td>
                    <td className="td text-right font-mono">{o.ratio ? `${Math.round(o.ratio)}×` : "âm"}</td>
                    <td className="td pr-6 text-data">{o.hint}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AsyncView>
      {chosen.length > 0 && (
        <div role="toolbar" aria-label={`Xử lý nhanh cho ${chosen.length} dòng đã chọn`} className="flex flex-wrap items-center gap-2 rounded-md bg-surface-sunken px-3 py-2">
          <span className="text-label">Đã chọn {chosen.length} giá trị</span>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => send("keep")}>Giữ nguyên</button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => send("replace_median")}>Thay bằng trung vị</button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => send("clip")}>Cắt về ngưỡng</button>
          <button type="button" className="btn btn-danger btn-sm" disabled={busy} onClick={() => send("delete_rows", {}, `Xóa ${chosen.length} dòng chứa giá trị ngoại lai? Ngày bị xóa sẽ thành ngày thiếu và phải điền lại. Có thể hoàn tác ở “Lịch sử xử lý”.`)}>Xóa dòng</button>
        </div>
      )}
      <div role="note" className="flex gap-2.5 rounded-md border border-warning-text bg-warning-bg p-3 text-caption">
        <span aria-hidden="true" className="inline-flex text-warning-text">{icons.warning}</span>
        <span>Xóa dòng làm chuỗi ngày bị đứt; adstock và mùa vụ tuần cần chuỗi liên tục. Ngày bị xóa sẽ được coi là thiếu và phải điền lại trước khi fit. Ưu tiên “Thay” hoặc “Cắt về ngưỡng”.</span>
      </div>
      {error && <p role="alert" className="m-0 text-data text-critical-text">{error}</p>}
      {noticeView}
      {dialog}
      <EditTableButton onClick={() => onEdit(chosen[0]?.row_id ?? null, "outliers")} />
    </Section>
  );
}

export function HistorySection({ projectId, query, onChanged }) {
  const [error, setError] = useState("");
  async function undo(id) {
    setError("");
    try {
      await qualityApi.undo({ params: { id: projectId, aid: id } });
      onChanged();
    } catch (err) {
      setError(err.message);
    }
  }
  return (
    <Section
      title="Lịch sử xử lý"
      aside={
        <span className="flex flex-wrap items-center gap-2 text-caption text-ink-secondary">
          Tệp gốc không bị sửa; mô hình dùng bản đã xử lý
          {apiMockMode !== "on" && (
            <>
              <a className="btn btn-secondary btn-sm" href={`/api/projects/${projectId}/data/export?format=csv`} download>Tải bản đã xử lý (CSV)</a>
              <a className="btn btn-secondary btn-sm" href={`/api/projects/${projectId}/data/export?format=parquet`} download>Parquet</a>
            </>
          )}
        </span>
      }
    >
      <AsyncView loading={<TableSkeleton rows={3} />} query={query} empty={<EmptyState title="Chưa có thao tác nào" description="Mỗi thao tác bạn áp dụng sẽ hiện ở đây. Hoàn tác được thao tác gần nhất." />} errorTitle="Không tải được lịch sử">
        {(items) => (
          <ol className="m-0 flex list-none flex-col p-0">
            {items.map((a) => (
              <li key={a.id} className="flex items-center gap-3 border-t border-line py-2.5">
                <span className="w-12 flex-none font-mono text-caption text-ink-muted">{formatTime(a.at)}</span>
                <span className="flex-1 text-data">{a.summary}</span>
                {a.undoable && <button type="button" className="btn btn-secondary btn-sm" onClick={() => undo(a.id)}>Hoàn tác</button>}
              </li>
            ))}
          </ol>
        )}
      </AsyncView>
      {error && <p role="alert" className="m-0 text-data text-critical-text">{error}</p>}
    </Section>
  );
}
