import { ApiError, endpoint } from "./client.js";
import { files, projects } from "./mocks/data.js";
import { createDataset, datasetOfProject, datasets, detachDataset, ROLE_LABELS } from "./mocks/datasets.js";
import { logActivity } from "./activity.js";

const dtypeOk = { date: ["date"], revenue: ["number"], discount: ["number"], channel: ["number"] };

function getDataset(projectId) {
  const d = datasetOfProject(projectId);
  if (!d) throw new ApiError("Không tìm thấy tập dữ liệu.", { status: 404 });
  return d;
}

function touch(d) {
  const p = projects[d.project_id];
  if (p) p.updated_at = new Date().toISOString();
}

function slug(name) {
  return (
    name
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/đ/gi, "d")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_|_$/g, "") || "nhom"
  );
}

export function effectiveChannels(dataset) {
  const grouped = new Set(dataset.groups.filter((g) => g.status === "applied").flatMap((g) => g.channel_ids));
  return [
    ...dataset.mapping.channels.filter((c) => c.column && !grouped.has(c.id)).map((c) => ({ id: c.id, name: c.name, column: c.column, group: false })),
    ...dataset.groups.filter((g) => g.status === "applied").map((g) => ({ id: g.id, name: g.name, column: g.column_name, group: true, members: g.channel_ids })),
  ];
}

export const datasetsApi = {
  forProject: endpoint({
    path: "/api/projects/{id}/dataset",
    implemented: true,
    mock: ({ params }) => {
      const d = datasetOfProject(params.id);
      return d ? { ...d, low_spend_channels: [] } : d;
    },
  }),
  attach: endpoint({
    method: "POST",
    path: "/api/projects/{id}/datasets",
    implemented: true,
    mock: ({ params, body }) => {
      const file = files.find((f) => String(f.id) === String(body.file_id));
      if (!file) throw new ApiError("Không tìm thấy tệp.", { status: 404 });
      if (!file.read_ok) throw new ApiError(`Tệp không đọc được: ${file.read_error}`, { status: 400 });
      if (file.project_id != null && String(file.project_id) !== String(params.id) && projects[file.project_id]) {
        throw new ApiError(`Tệp đang được dự án “${projects[file.project_id].name}” dùng.`, { status: 409 });
      }
      if (datasetOfProject(params.id)) {
        for (const f of files) if (String(f.project_id) === String(params.id)) f.project_id = null;
        detachDataset(params.id);
      }
      file.project_id = Number(params.id);
      const d = createDataset(params.id, file);
      touch(d);
      logActivity({ type: "data", action: `Chọn tệp ${file.name} cho dự án`, project_id: Number(params.id) });
      return d;
    },
  }),
  columns: endpoint({
    path: "/api/projects/{id}/columns",
    implemented: true,
    mock: ({ params, query }) => {
      const d = getDataset(params.id);
      if (query.unmapped !== "true") return d.columns;
      const used = new Set([d.mapping.date, d.mapping.revenue, d.mapping.discount, ...d.mapping.channels.map((c) => c.column)]);
      return d.columns.filter((c) => !used.has(c.name));
    },
  }),
  putMapping: endpoint({
    method: "PUT",
    path: "/api/projects/{id}/mapping",
    implemented: true,
    mock: ({ params, body }) => {
      const d = getDataset(params.id);
      const missing = [];
      if (!body.date) missing.push(ROLE_LABELS.date);
      if (!body.revenue) missing.push(ROLE_LABELS.revenue);
      const channels = (body.channels || []).filter((c) => c.column);
      if (channels.length < 1) missing.push("Ít nhất 1 kênh chi tiêu");
      if (missing.length) throw new ApiError(`Thiếu vai trò bắt buộc: ${missing.join(", ")}.`, { status: 400 });

      const seen = new Map();
      const rows = [
        ["date", ROLE_LABELS.date, body.date],
        ["revenue", ROLE_LABELS.revenue, body.revenue],
        ...(body.discount ? [["discount", ROLE_LABELS.discount, body.discount]] : []),
        ...channels.map((c) => ["channel", c.name || c.column, c.column]),
      ];
      for (const [kind, label, col] of rows) {
        if (!col) continue;
        const meta = d.columns.find((c) => c.name === col);
        if (!meta) throw new ApiError(`Cột “${col}” không có trong tệp.`, { status: 400 });
        if (!dtypeOk[kind].includes(meta.dtype)) {
          throw new ApiError(`Cột “${col}” (${meta.dtype}) không hợp lệ cho vai trò “${label}”.`, { status: 400 });
        }
        if (seen.has(col)) throw new ApiError(`Cột “${col}” đang gán cho cả “${seen.get(col)}” và “${label}”.`, { status: 400 });
        seen.set(col, label);
      }
      const names = channels.map((c) => c.name?.trim());
      if (names.some((n) => !n)) throw new ApiError("Mỗi kênh chi tiêu cần có tên.", { status: 400 });
      if (new Set(names).size !== names.length) throw new ApiError("Tên kênh bị trùng.", { status: 400 });

      const keep = new Set(channels.map((c) => c.id));
      d.groups = d.groups
        .map((g) => ({ ...g, channel_ids: g.channel_ids.filter((id) => keep.has(id)) }))
        .filter((g) => g.channel_ids.length >= 2);
      d.mapping = { date: body.date, revenue: body.revenue, discount: body.discount || null, channels, saved_at: new Date().toISOString() };
      touch(d);
      logActivity({ type: "data", action: `Lưu ánh xạ ${rows.filter((r) => r[2]).length} cột`, project_id: d.project_id });
      return { ...d, low_spend_channels: [] };
    },
  }),
  components: endpoint({
    path: "/api/projects/{id}/components",
    implemented: true,
    mock: ({ params }) => {
      const d = getDataset(params.id);
      const m = d.mapping;
      const channels = effectiveChannels(d);
      return {
        target: { enabled: !!m.revenue, reason: m.revenue ? null : "Chưa gán cột doanh thu." },
        discount: { enabled: !!m.discount, reason: m.discount ? null : "Không có cột giảm giá: mô hình không tách được tác động khuyến mãi." },
        channels: { enabled: m.channels.some((c) => c.column), count: channels.length, reason: null },
      };
    },
  }),
  groups: {
    create: endpoint({
      method: "POST",
      path: "/api/projects/{id}/channel-groups",
      implemented: true,
      mock: ({ params, body }) => {
        const d = getDataset(params.id);
        const name = body.name?.trim();
        if (!name) throw new ApiError("Hãy đặt tên nhóm.", { status: 400 });
        if (!body.channel_ids || body.channel_ids.length < 2) throw new ApiError("Chọn ít nhất 2 kênh để gộp.", { status: 400 });
        if (d.groups.some((g) => g.name.toLowerCase() === name.toLowerCase())) throw new ApiError(`Đã có nhóm tên “${name}”.`, { status: 409 });
        for (const id of body.channel_ids) {
          const other = d.groups.find((g) => g.channel_ids.includes(id));
          if (other) throw new ApiError(`Một kênh chỉ thuộc một nhóm: đã nằm trong nhóm “${other.name}”.`, { status: 409 });
        }
        const group = {
          id: `g${Date.now()}`,
          name,
          column_name: body.column_name?.trim() || `${slug(name)}_spend`,
          channel_ids: body.channel_ids,
          status: "draft",
        };
        d.groups.push(group);
        return group;
      },
    }),
    update: endpoint({
      method: "PUT",
      path: "/api/projects/{id}/channel-groups/{gid}",
      implemented: true,
      mock: ({ params, body }) => {
        const d = getDataset(params.id);
        const g = d.groups.find((x) => x.id === params.gid);
        if (!g) throw new ApiError("Không tìm thấy nhóm.", { status: 404 });
        if (body.channel_ids !== undefined) {
          if (body.channel_ids.length < 2) throw new ApiError("Nhóm cần ít nhất 2 kênh. Hãy bỏ nhóm nếu không muốn gộp nữa.", { status: 400 });
          g.channel_ids = body.channel_ids;
        }
        if (body.name !== undefined) g.name = body.name.trim() || g.name;
        if (body.column_name !== undefined) g.column_name = body.column_name.trim() || g.column_name;
        if (body.status) {
          g.status = body.status;
          touch(d);
          logActivity({
            type: "decision",
            action: body.status === "applied" ? `Áp dụng nhóm kênh “${g.name}” (${g.channel_ids.length} kênh)` : `Chuyển nhóm “${g.name}” về nháp`,
            project_id: d.project_id,
          });
        }
        return g;
      },
    }),
    remove: endpoint({
      method: "DELETE",
      path: "/api/projects/{id}/channel-groups/{gid}",
      implemented: true,
      mock: ({ params }) => {
        const d = getDataset(params.id);
        const g = d.groups.find((x) => x.id === params.gid);
        if (!g) throw new ApiError("Không tìm thấy nhóm.", { status: 404 });
        d.groups = d.groups.filter((x) => x.id !== params.gid);
        if (g.status === "applied") logActivity({ type: "decision", action: `Bỏ nhóm kênh “${g.name}”`, project_id: d.project_id });
        return {};
      },
    }),
  },
};
