import { ApiError, endpoint } from "./client.js";
import { effectiveChannels } from "./datasets.js";
import { projects } from "./mocks/data.js";
import { datasetOfProject } from "./mocks/datasets.js";
import { transformOptions } from "./mocks/admin.js";
import { defaultTransform, describeRule, detectAnomalies, featuresState, lognormalFrom, priorOptions, priorView, resolvePrior, ruleDates } from "./mocks/features.js";

const PRIOR_SOURCES = ["learned", "default", "manual"];
const mockIndustry = (projectId) => projects[projectId]?.company?.industry ?? null;
import { logActivity } from "./activity.js";

const log = (projectId, type, action) => logActivity({ type, action, project_id: Number(projectId) });
const dmy = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;

function validateRule(rule) {
  if (!rule?.type) throw new ApiError("Hãy chọn cách xác định ngày.", { status: 400 });
  if (rule.type === "fixed" || rule.type === "lunar") {
    if (!(rule.day >= 1 && rule.day <= 31) || !(rule.month >= 1 && rule.month <= 12)) throw new ApiError("Ngày hoặc tháng không hợp lệ.", { status: 400 });
  }
  if (rule.type === "once" && !/^\d{4}-\d{2}-\d{2}$/.test(rule.start_date || "")) throw new ApiError("Ngày bắt đầu không hợp lệ.", { status: 400 });
  if (rule.type === "nth_weekday" && !(rule.month >= 1 && rule.month <= 12)) throw new ApiError("Tháng không hợp lệ.", { status: 400 });
  if (!(rule.duration_days >= 1 && rule.duration_days <= 30)) throw new ApiError("Số ngày kéo dài phải từ 1 đến 30.", { status: 400 });
}

export const featuresApi = {
  anomalies: endpoint({
    path: "/api/projects/{id}/revenue-anomalies",
    implemented: true,
    mock: ({ params }) => {
      const a = detectAnomalies(params.id);
      if (!a) throw new ApiError("Dự án chưa có tập dữ liệu. Hãy chọn tệp ở Bước 1.", { status: 404 });
      return a;
    },
  }),
  decide: endpoint({
    method: "PUT",
    path: "/api/projects/{id}/revenue-anomalies/{aid}",
    implemented: true,
    mock: ({ params, body }) => {
      const f = featuresState(params.id);
      if (!params.aid.startsWith("regime-")) throw new ApiError("Ngày gai không còn cần quyết định; hãy thêm sự kiện một lần nếu cần.", { status: 400 });
      if (body.decision === "regime_shift" && !/^\d{4}-\d{2}-\d{2}$/.test(body.start_date || "")) throw new ApiError("Ngày bắt đầu chế độ mới không hợp lệ.", { status: 400 });
      if (body.decision === null) delete f.decisions[params.aid];
      else f.decisions[params.aid] = { ...body };
      const label = {
        keep: "Giữ nguyên biến động doanh thu",
        regime_shift: `Đánh dấu đổi chế độ từ ${body.start_date ? dmy(body.start_date) : ""}${body.reason ? ` (${body.reason})` : ""}`,
      }[body.decision];
      if (label) log(params.id, "decision", label);
      projects[params.id] && (projects[params.id].updated_at = new Date().toISOString());
      return f.decisions[params.aid] ?? null;
    },
  }),

  events: {
    list: endpoint({ path: "/api/projects/{id}/calendar-events", implemented: true, mock: ({ params }) => featuresState(params.id).events.map((e) => ({ ...e, description: describeRule(e.rule) })) }),
    create: endpoint({
      method: "POST",
      path: "/api/projects/{id}/calendar-events",
    implemented: true,
      mock: ({ params, body }) => {
        const f = featuresState(params.id);
        if (!body.name?.trim()) throw new ApiError("Hãy đặt tên sự kiện.", { status: 400 });
        validateRule(body.rule);
        const ev = { id: `ev-${Date.now()}`, name: body.name.trim(), builtin: false, enabled: true, rule: body.rule };
        f.events.push(ev);
        log(params.id, "decision", `Thêm sự kiện lịch “${ev.name}”`);
        return ev;
      },
    }),
    update: endpoint({
      method: "PUT",
      path: "/api/projects/{id}/calendar-events/{eid}",
    implemented: true,
      mock: ({ params, body }) => {
        const f = featuresState(params.id);
        const ev = f.events.find((e) => e.id === params.eid);
        if (!ev) throw new ApiError("Không tìm thấy sự kiện.", { status: 404 });
        if (body.rule) validateRule(body.rule);
        if (body.name !== undefined && !body.name.trim()) throw new ApiError("Hãy đặt tên sự kiện.", { status: 400 });
        Object.assign(ev, { ...(body.name !== undefined && { name: body.name.trim() }), ...(body.rule && { rule: body.rule }), ...(body.enabled !== undefined && { enabled: body.enabled }) });
        log(params.id, "decision", body.enabled !== undefined && !body.rule ? `${ev.enabled ? "Bật" : "Tắt"} sự kiện lịch “${ev.name}”` : `Sửa sự kiện lịch “${ev.name}”`);
        return ev;
      },
    }),
    remove: endpoint({
      method: "DELETE",
      path: "/api/projects/{id}/calendar-events/{eid}",
    implemented: true,
      mock: ({ params }) => {
        const f = featuresState(params.id);
        const ev = f.events.find((e) => e.id === params.eid);
        if (!ev) throw new ApiError("Không tìm thấy sự kiện.", { status: 404 });
        f.events = f.events.filter((e) => e.id !== params.eid);
        log(params.id, "decision", `Xóa sự kiện lịch “${ev.name}”`);
        return {};
      },
    }),
    preview: endpoint({
      method: "POST",
      path: "/api/projects/{id}/calendar-events/preview",
    implemented: true,
      mock: ({ body }) => {
        validateRule(body.rule);
        if (body.rule.type === "once") {
          const y0 = Number(body.rule.start_date.slice(0, 4));
          const years = [y0, y0 + 1].map((y) => ({ year: y, dates: ruleDates(body.rule, y) })).filter((y) => y.dates.length);
          return { years, note: null };
        }
        if (body.rule.type === "lunar") return { years: [], note: "Âm lịch cần bảng quy đổi; backend sẽ tính ngày dương cho từng năm." };
        return { years: [2024, 2025, 2026].map((y) => ({ year: y, dates: ruleDates(body.rule, y) })), note: null };
      },
    }),
  },

  transforms: {
    get: endpoint({
      path: "/api/projects/{id}/channel-transforms",
    implemented: true,
      mock: ({ params }) => {
        const d = datasetOfProject(params.id);
        if (!d) throw new ApiError("Dự án chưa có tập dữ liệu. Hãy chọn tệp ở Bước 1.", { status: 404 });
        const f = featuresState(params.id);
        const transform_options = transformOptions();
        return effectiveChannels(d).map((c) => {
          const t = f.transforms[c.id] ?? defaultTransform(c);
          const options = priorOptions(c, mockIndustry(params.id));
          return { channel: c, ...t, prior_options: options, resolved_prior: resolvePrior(t.roi_prior, options), transform_options };
        });
      },
    }),
    put: endpoint({
      method: "PUT",
      path: "/api/projects/{id}/channel-transforms",
    implemented: true,
      mock: ({ params, body }) => {
        const f = featuresState(params.id);
        for (const t of body.channels) {
          if (!(t.max_lag >= 1 && t.max_lag <= 60)) throw new ApiError("Lag tối đa phải từ 1 đến 60 ngày.", { status: 400 });
          const p = t.roi_prior;
          if (!PRIOR_SOURCES.includes(p?.source)) throw new ApiError("Nguồn prior ROI không hợp lệ.", { status: 400 });
          if (p.source === "manual") {
            const { median, hdi_low, hdi_high } = p;
            if (![median, hdi_low, hdi_high].every((x) => x > 0)) throw new ApiError("Prior ROI phải gồm các số dương.", { status: 400 });
            if (!(hdi_low < median && median < hdi_high)) throw new ApiError("Cần cận dưới < trung vị < cận trên.", { status: 400 });
          }
          f.transforms[t.channel_id] = { channel_id: t.channel_id, adstock: t.adstock, max_lag: Number(t.max_lag), saturation: t.saturation, roi_prior: p };
        }
        log(params.id, "decision", `Lưu cấu hình adstock, bão hòa và prior cho ${body.channels.length} kênh`);
        return {};
      },
    }),
    reset: endpoint({
      method: "POST",
      path: "/api/projects/{id}/channel-transforms/reset",
    implemented: true,
      mock: ({ params }) => {
        featuresState(params.id).transforms = {};
        log(params.id, "decision", "Khôi phục mặc định adstock, bão hòa và prior");
        return {};
      },
    }),
    priorPreview: endpoint({
      method: "POST",
      path: "/api/projects/{id}/channel-transforms/prior-preview",
    implemented: true,
      mock: ({ params, body }) => {
        const { median, hdi_low, hdi_high, channel_id } = body;
        if (![median, hdi_low, hdi_high].every((x) => x > 0) || !(hdi_low < median && median < hdi_high)) throw new ApiError("Cần cận dưới < trung vị < cận trên (đều dương).", { status: 400 });
        const d = datasetOfProject(params.id);
        const channel = d ? effectiveChannels(d).find((c) => String(c.id) === String(channel_id)) : null;
        const options = priorOptions(channel ?? {}, mockIndustry(params.id));
        const reference = options.learned ?? { ...options.default, label: `${options.default.label}. ${options.learned_unavailable_reason}` };
        const view = priorView({ manual: { median, hdi_low, hdi_high, ...lognormalFrom(body) }, reference });
        return { manual: view.linear.curves.manual, reference: view.linear.curves.reference, reference_source: reference.source, reference_label: reference.label, view };
      },
    }),
  },

  complete: endpoint({
    method: "POST",
    path: "/api/projects/{id}/features/complete",
    implemented: true,
    mock: ({ params }) => {
      const p = projects[params.id];
      p.current_step = "modeling";
      p.updated_at = new Date().toISOString();
      return { ok: true };
    },
  }),
};
