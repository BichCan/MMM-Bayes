import { ApiError, endpoint } from "./client.js";
import { logActivity } from "./activity.js";
import { findFit } from "./mocks/model.js";
import { curveModels, periodOf } from "./mocks/report.js";

const DAY = 86_400_000;
const days = (from, to) => Math.round((new Date(`${to}T00:00:00Z`) - new Date(`${from}T00:00:00Z`)) / DAY) + 1;
const r0 = (x) => Math.round(x);
const band = (mean, lo, hi) => ({ mean: r0(mean), hdi_low: r0(lo), hdi_high: r0(hi) });

const scenarios = {};

function ctx(fitId) {
  const fit = findFit(fitId);
  const cm = fit && curveModels(fitId, periodOf({}));
  if (!cm) throw new ApiError(`Lần fit ${fitId} chưa có kết quả để tối ưu.`, { status: 404 });
  return { fit, ...cm };
}

function checkRange(from, to) {
  if (!from || !to) throw new ApiError("Hãy chọn từ ngày và đến ngày.", { status: 400 });
  if (to < from) throw new ApiError("Ngày kết thúc phải sau hoặc bằng ngày bắt đầu.", { status: 400 });
}

function expectedOf(models, revenuePerDay, N, amounts, eventCount) {
  const baseDaily = revenuePerDay - models.reduce((a, m) => a + m.y(m.cur), 0);
  const base = Math.max(0, baseDaily) * N * (1 + 0.02 * eventCount);
  let mean = base;
  let low = base * 0.96;
  let high = base * 1.04;
  for (const m of models) {
    const v = m.y((amounts[m.id] ?? 0) / N) * N;
    mean += v;
    low += v * m.wLow;
    high += v * m.wHigh;
  }
  return { mean, low, high };
}

const phi = (z) => 0.5 * (1 + Math.tanh(0.7978845608 * (z + 0.044715 * z ** 3)));

function compare(models, revenuePerDay, N, a0, a1, eventCount) {
  const r0v = expectedOf(models, revenuePerDay, N, a0, eventCount);
  const r1v = expectedOf(models, revenuePerDay, N, a1, eventCount);
  let lo = 0;
  let hi = 0;
  for (const m of models) {
    const d = m.y((a1[m.id] ?? 0) / N) * N - m.y((a0[m.id] ?? 0) / N) * N;
    const x = d * m.wLow;
    const y = d * m.wHigh;
    lo += Math.min(x, y);
    hi += Math.max(x, y);
  }
  const mean = r1v.mean - r0v.mean;
  const sd = ((hi - lo) * 0.45) / 2 / 1.88 || 1;
  const w = (hi - lo) * 0.45 / 2;
  return {
    current: band(r0v.mean, r0v.low, r0v.high),
    proposed: band(r1v.mean, r1v.low, r1v.high),
    delta_abs: band(mean, mean - w, mean + w),
    delta_pct: { mean: mean / r0v.mean, hdi_low: (mean - w) / r0v.mean, hdi_high: (mean + w) / r0v.mean },
    p_better: Math.min(0.99, Math.max(0.01, phi(mean / sd))),
  };
}

function validate(body, models) {
  checkRange(body.from, body.to);
  if (!(body.budget > 0)) throw new ApiError("Tổng ngân sách phải lớn hơn 0.", { status: 400 });
  const byId = Object.fromEntries((body.constraints || []).map((c) => [c.channel, c]));
  let sumMin = 0;
  let sumMax = 0;
  for (const m of models) {
    const c = byId[m.id] ?? { min: 0, max: body.budget };
    if (c.min < 0 || c.max < c.min) throw new ApiError(`Ràng buộc của ${m.name} không hợp lệ: tối đa phải lớn hơn hoặc bằng tối thiểu.`, { status: 400 });
    sumMin += c.min;
    sumMax += c.max;
  }
  if (sumMin > body.budget) throw new ApiError(`Không khả thi: tổng tối thiểu (${r0(sumMin).toLocaleString("vi-VN")}) lớn hơn ngân sách (${r0(body.budget).toLocaleString("vi-VN")}).`, { status: 422, payload: { error: "infeasible" } });
  if (sumMax < body.budget) throw new ApiError(`Không khả thi: tổng tối đa (${r0(sumMax).toLocaleString("vi-VN")}) nhỏ hơn ngân sách (${r0(body.budget).toLocaleString("vi-VN")}).`, { status: 422, payload: { error: "infeasible" } });
  return byId;
}

export const optimizeApi = {
  defaults: endpoint({
    implemented: true,
    path: "/api/fits/{id}/optimize/defaults",
    mock: ({ params }) => {
      const { models } = ctx(params.id);
      return {
        from: "2026-01-01",
        to: "2026-02-28",
        channels: models.map((m) => ({ id: m.id, name: m.name, index: m.index, evidence: m.evidence, group: m.group, current_daily: Math.round(m.cur * 100) / 100 })),
      };
    },
  }),

  run: endpoint({
    method: "POST",
    implemented: true,
    path: "/api/fits/{id}/optimize",
    mock: ({ params, body }) => {
      const { fit, models, revenuePerDay } = ctx(params.id);
      const byId = validate(body, models);
      const N = days(body.from, body.to);
      const events = (body.events || []).length;
      const cur = Object.fromEntries(models.map((m) => [m.id, m.cur * N]));
      const alloc = Object.fromEntries(models.map((m) => [m.id, byId[m.id]?.min ?? 0]));
      let left = body.budget - Object.values(alloc).reduce((a, b) => a + b, 0);
      const step = Math.max(body.budget / 600, 1);
      while (left > 1e-6) {
        let best = null;
        let bestGain = -1;
        for (const m of models) {
          const max = byId[m.id]?.max ?? body.budget;
          if (alloc[m.id] >= max - 1e-9) continue;
          const g = m.dy(alloc[m.id] / N);
          if (g > bestGain) {
            bestGain = g;
            best = m;
          }
        }
        if (!best) break;
        const inc = Math.min(step, left, (byId[best.id]?.max ?? body.budget) - alloc[best.id]);
        alloc[best.id] += inc;
        left -= inc;
      }
      const fixed = Object.fromEntries(models.map((m) => [m.id, r0(alloc[m.id])]));
      const gap = r0(body.budget) - Object.values(fixed).reduce((a, b) => a + b, 0);
      const biggest = models.reduce((a, m) => (fixed[m.id] > fixed[a.id] ? m : a), models[0]);
      fixed[biggest.id] += gap;
      const cmp = compare(models, revenuePerDay, N, cur, fixed, events);
      logActivity({ type: "decision", action: `Tính phân bổ đề xuất cho ${days(body.from, body.to)} ngày`, detail: `Ngân sách ${r0(body.budget).toLocaleString("vi-VN")}`, project_id: fit.project_id });
      return {
        days: N,
        budget: r0(body.budget),
        expected_current: cmp.current,
        expected_proposed: cmp.proposed,
        delta: { pct: cmp.delta_pct, abs: cmp.delta_abs },
        p_better: cmp.p_better,
        channels: models.map((m) => {
          const c = byId[m.id];
          const p = fixed[m.id];
          const g = m.dy(p / N);
          const k = m.mroi.mean ? g / m.mroi.mean : 1;
          let note = "";
          if (c && p >= c.max - 0.5) note = "Chạm ngưỡng tối đa";
          else if (c && p <= c.min + 0.5) note = "Chạm ngưỡng tối thiểu";
          if (m.evidence === "insufficient") note = `${note ? `${note}, ` : ""}Không đủ bằng chứng: nên giữ gần mức hiện tại`;
          return {
            id: m.id,
            name: m.name,
            index: m.index,
            current: r0(cur[m.id]),
            proposed: p,
            mroi_at_proposed: { mean: Math.round(g * 100) / 100, hdi_low: Math.round(m.mroi.hdi_low * k * 100) / 100, hdi_high: Math.round(m.mroi.hdi_high * k * 100) / 100 },
            evidence: m.evidence,
            note,
          };
        }),
      };
    },
  }),

  simulate: endpoint({
    method: "POST",
    implemented: true,
    path: "/api/fits/{id}/simulate",
    mock: ({ params, body }) => {
      const { models, revenuePerDay } = ctx(params.id);
      checkRange(body.from, body.to);
      const N = days(body.from, body.to);
      const cur = Object.fromEntries(models.map((m) => [m.id, m.cur * N]));
      const alloc = Object.fromEntries(body.allocation.map((a) => [a.channel, Number(a.amount) || 0]));
      const cmp = compare(models, revenuePerDay, N, cur, alloc, (body.events || []).length);
      return {
        expected: cmp.proposed,
        delta: { pct: cmp.delta_pct, abs: cmp.delta_abs },
        p_better: cmp.p_better,
        mroi: Object.fromEntries(models.map((m) => {
          const g = m.dy((alloc[m.id] ?? 0) / N);
          const k = m.mroi.mean ? g / m.mroi.mean : 1;
          return [m.id, { mean: Math.round(g * 100) / 100, hdi_low: Math.round(m.mroi.hdi_low * k * 100) / 100, hdi_high: Math.round(m.mroi.hdi_high * k * 100) / 100 }];
        })),
      };
    },
  }),

  scenarios: {
    list: endpoint({ implemented: true,
    path: "/api/projects/{id}/scenarios", mock: ({ params }) => [...(scenarios[params.id] ?? [])].reverse() }),
    create: endpoint({
      method: "POST",
      implemented: true,
    path: "/api/projects/{id}/scenarios",
      mock: ({ params, body }) => {
        if (!body.name?.trim()) throw new ApiError("Hãy đặt tên cho kịch bản.", { status: 400 });
        const s = { id: Date.now(), created_at: new Date().toISOString(), ...body, name: body.name.trim() };
        (scenarios[params.id] ??= []).push(s);
        logActivity({ type: "export", action: `Lưu kịch bản “${s.name}”`, project_id: Number(params.id) });
        return s;
      },
    }),
    remove: endpoint({
      method: "DELETE",
      implemented: true,
      path: "/api/projects/{id}/scenarios/{sid}",
      mock: ({ params }) => {
        const list = scenarios[params.id] ?? [];
        const i = list.findIndex((s) => String(s.id) === String(params.sid));
        if (i < 0) throw new ApiError("Không tìm thấy kịch bản.", { status: 404 });
        const [s] = list.splice(i, 1);
        logActivity({ type: "delete", action: `Xóa kịch bản “${s.name}”`, project_id: Number(params.id) });
        return { deleted: true };
      },
    }),
  },
};

export function scenarioToCsv(rows, unit) {
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const head = ["Kênh", `Hiện tại (${unit})`, `Đề xuất (${unit})`, `Chỉnh tay (${unit})`];
  return "﻿" + [head, ...rows.map((r) => [r.name, r.current, r.proposed, r.manual])].map((l) => l.map(esc).join(",")).join("\r\n");
}
