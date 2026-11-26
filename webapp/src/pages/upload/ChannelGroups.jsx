import { useState } from "react";
import { datasetsApi, effectiveChannels } from "../../api/datasets.js";
import { SERIES_COLORS } from "./MappingTable.jsx";

function Chip({ channel, color, onRemove, disabled }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-sm bg-surface-sunken px-2 py-1 text-data">
      <span aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color }} />
      {channel.name}
      {onRemove && (
        <button type="button" className="border-0 bg-transparent px-0.5 text-ink-secondary disabled:opacity-40" disabled={disabled} aria-label={`Bỏ ${channel.name} khỏi nhóm`} onClick={onRemove}>
          ✕
        </button>
      )}
    </span>
  );
}

function GroupCard({ group, dataset, onChanged, onError }) {
  const channels = dataset.mapping.channels;
  const members = group.channel_ids.map((id) => channels.find((c) => c.id === id)).filter(Boolean);
  const [name, setName] = useState(group.name);
  const [column, setColumn] = useState(group.column_name);
  const applied = group.status === "applied";
  const dirty = name !== group.name || column !== group.column_name;

  async function run(fn) {
    onError("");
    try {
      await fn();
      onChanged();
    } catch (err) {
      onError(err.message);
    }
  }
  const call = (body) => datasetsApi.groups.update({ params: { id: dataset.project_id, gid: group.id }, body });
  const formula = `${column} = ${members.map((m) => m.column).join(" + ")}`;

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line p-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-[200px] flex-[1_1_220px] flex-col gap-1">
          <label className="text-label" htmlFor={`gn-${group.id}`}>Tên nhóm</label>
          <input id={`gn-${group.id}`} className="field" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="flex min-w-[200px] flex-[1_1_220px] flex-col gap-1">
          <label className="text-label" htmlFor={`gc-${group.id}`}>Tên cột gộp (tự sinh, sửa được)</label>
          <input id={`gc-${group.id}`} className="field font-mono" value={column} onChange={(e) => setColumn(e.target.value)} />
        </div>
        <span className={`pb-2.5 text-caption ${applied ? "text-good-text" : "text-ink-muted"}`}>{applied ? "Đã áp dụng" : "Bản nháp, chưa áp dụng"}</span>
        {dirty && <button type="button" className="btn btn-secondary" onClick={() => run(() => call({ name, column_name: column }))}>Lưu tên</button>}
        {applied ? (
          <>
            <button type="button" className="btn btn-secondary" onClick={() => run(() => call({ status: "draft" }))}>Chuyển về nháp</button>
            <button type="button" className="btn btn-secondary" onClick={() => run(() => datasetsApi.groups.remove({ params: { id: dataset.project_id, gid: group.id } }))}>Bỏ nhóm</button>
          </>
        ) : (
          <>
            <button type="button" className="btn btn-secondary" onClick={() => run(() => datasetsApi.groups.remove({ params: { id: dataset.project_id, gid: group.id } }))}>Bỏ nháp</button>
            <button type="button" className="btn btn-primary" disabled={dirty} onClick={() => run(() => call({ status: "applied" }))}>Áp dụng nhóm</button>
          </>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-label">Gồm:</span>
        {members.map((m) => (
          <Chip
            key={m.id}
            channel={m}
            color={SERIES_COLORS[channels.indexOf(m) % SERIES_COLORS.length]}
            disabled={members.length <= 2}
            onRemove={() => run(() => call({ channel_ids: group.channel_ids.filter((id) => id !== m.id) }))}
          />
        ))}
        <span className="ml-auto font-mono text-caption text-ink-muted">{formula}</span>
      </div>
    </div>
  );
}

function NewGroup({ dataset, onChanged, onError }) {
  const channels = dataset.mapping.channels.filter((c) => c.column);
  const taken = new Map(dataset.groups.flatMap((g) => g.channel_ids.map((id) => [id, g.name])));
  const [name, setName] = useState("");
  const [picked, setPicked] = useState([]);
  const [busy, setBusy] = useState(false);

  async function create() {
    setBusy(true);
    onError("");
    try {
      await datasetsApi.groups.create({ params: { id: dataset.project_id }, body: { name, channel_ids: picked } });
      setName("");
      setPicked([]);
      onChanged();
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-md border-[1.5px] border-dashed border-line-strong bg-[#fbfbf9] p-4">
      <span className="text-body font-medium">Tạo nhóm mới</span>
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex min-w-[200px] flex-[1_1_220px] flex-col gap-1">
          <label htmlFor="new-group" className="text-label">Tên nhóm</label>
          <input id="new-group" className="field" placeholder="VD: Google" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <fieldset className="m-0 flex min-w-0 flex-[3_1_420px] flex-wrap items-center gap-x-4 gap-y-2 border-0 p-0">
          <legend className="pb-1.5 text-label">Chọn ít nhất 2 kênh</legend>
          {channels.map((c) => {
            const inGroup = taken.get(c.id);
            return (
              <label key={c.id} className={`flex items-center gap-2 text-data ${inGroup ? "text-ink-muted" : ""}`}>
                <input
                  type="checkbox"
                  className="m-0 h-4 w-4 accent-brand"
                  disabled={!!inGroup}
                  checked={picked.includes(c.id)}
                  onChange={(e) => setPicked((p) => (e.target.checked ? [...p, c.id] : p.filter((x) => x !== c.id)))}
                />
                {c.name}
                {inGroup && <span className="text-caption">(đã ở nhóm {inGroup})</span>}
              </label>
            );
          })}
        </fieldset>
        <button type="button" className="btn btn-primary" disabled={busy || !name.trim() || picked.length < 2} onClick={create}>
          Tạo nhóm
        </button>
      </div>
    </div>
  );
}

export default function ChannelGroups({ dataset, mappingDirty, onChanged }) {
  const [error, setError] = useState("");
  const withDrafts = effectiveChannels({ ...dataset, groups: dataset.groups.map((g) => ({ ...g, status: "applied" })) });
  const now = effectiveChannels(dataset);
  const hasDraft = dataset.groups.some((g) => g.status === "draft");
  const list = (arr) => arr.map((c, i) => (c.group ? <strong key={c.id} className="font-semibold">{c.name} (gộp)</strong> : <span key={c.id}>{c.name}</span>)).flatMap((el, i) => (i ? [", ", el] : [el]));

  return (
    <section className="card flex flex-col gap-4 px-6 py-5">
      <div className="flex flex-col gap-0.5">
        <h2 className="m-0 text-section-title">Gộp nhóm kênh <span className="text-caption font-normal text-ink-muted">không bắt buộc</span></h2>
        <span className="text-caption text-ink-secondary">
          Hệ thống cộng chi tiêu các kênh trong nhóm theo từng ngày thành một cột mới mang tên nhóm. Khi fit, mô hình chỉ dùng cột gộp và không dùng các kênh thành phần nữa, nên ROI được báo cho cả nhóm, không tách được từng kênh con.
        </span>
      </div>

      {mappingDirty && (
        <p role="note" className="m-0 rounded-md border border-warning-text bg-warning-bg p-3 text-data">
          Ánh xạ cột có thay đổi chưa lưu. Hãy bấm “Lưu ánh xạ” trước khi tạo hoặc sửa nhóm.
        </p>
      )}
      {error && <p role="alert" className="m-0 rounded-md border border-critical-text bg-critical-bg p-3 text-data text-critical-text">{error}</p>}

      <div className={`flex flex-col gap-4 ${mappingDirty ? "pointer-events-none opacity-50" : ""}`} aria-disabled={mappingDirty} inert={mappingDirty ? "" : undefined}>
        {dataset.groups.map((g) => (
          <GroupCard key={`${g.id}-${g.name}-${g.column_name}-${g.channel_ids.join()}`} group={g} dataset={dataset} onChanged={onChanged} onError={setError} />
        ))}
        <NewGroup dataset={dataset} onChanged={onChanged} onError={setError} />
      </div>

      <div className="flex flex-col gap-1 border-t border-line pt-3 text-caption">
        <span>
          <span className="text-label">Mô hình sẽ dùng {now.length} kênh:</span> {list(now)}
        </span>
        {hasDraft && (
          <span className="text-ink-secondary">
            Nếu áp dụng các nhóm nháp: {withDrafts.length} kênh, {list(withDrafts)}
          </span>
        )}
        <span className="text-ink-muted">Cột gộp được tính sau khi xử lý giá trị thiếu ở bước 2; tệp gốc giữ nguyên.</span>
      </div>
    </section>
  );
}
