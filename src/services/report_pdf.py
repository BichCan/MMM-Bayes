from __future__ import annotations

import io
from datetime import date
from typing import Any

from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure

A4 = (8.27, 11.69)
FONT = {"font.family": "DejaVu Sans", "font.size": 9, "pdf.fonttype": 42}
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
COMPONENTS = {"base": ("Nền (trend)", "#cad4d1"), "seasonality": ("Mùa vụ", "#bcd3ea"), "events": ("Sự kiện", "#c9b8f0")}
INK, MUTED, WARN = "#1f2937", "#6b7280", "#b45309"
CURVES_PER_PAGE = 6
MAX_TABLE_ROWS = 24
DATE_FORMATS = ["%Y", "%m/%Y", "%d/%m", "%H:%M", "%H:%M", "%S"]
DATE_ZERO_FORMATS = ["", "%Y", "%m/%Y", "%d/%m", "%H:%M", "%H:%M"]
DATE_OFFSET_FORMATS = ["", "%Y", "%m/%Y", "%d/%m/%Y", "%d/%m/%Y", "%d/%m/%Y %H:%M"]


def fmt(n: float | None, digits: int = 1) -> str:
    if n is None:
        return "—"
    text = f"{n:,.{digits}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def band(b: dict[str, Any] | None, digits: int = 2, unit: str = "") -> str:
    if not b or b.get("mean") is None:
        return "—"
    if b.get("hdi_low") is None:
        return f"{fmt(b['mean'], digits)}{unit}"
    return f"{fmt(b['mean'], digits)}{unit} ({fmt(b['hdi_low'], digits)}–{fmt(b['hdi_high'], digits)})"


def tick(v: float) -> str:
    return fmt(v, 0 if float(v).is_integer() else (1 if abs(v) >= 10 else 2))


def color_of(index: int) -> str:
    return SERIES_COLORS[index % len(SERIES_COLORS)]


def _page(title: str, report: dict[str, Any], page_no: int) -> Figure:
    fig = Figure(figsize=A4)
    meta = report["meta"]
    fig.text(0.07, 0.965, title, fontsize=14, weight="bold", color=INK)
    fig.text(0.07, 0.945, f"{meta.get('company') or meta.get('project_name') or ''} · lần fit #{meta.get('number')} · {report['period_label']}",
             fontsize=8.5, color=MUTED)
    fig.text(0.93, 0.025, f"Trang {page_no}", fontsize=8, color=MUTED, ha="right")
    fig.text(0.07, 0.025, f"BayesMix · tạo ngày {report['generated_at']}", fontsize=8, color=MUTED)
    return fig


def _summary_lines(report: dict[str, Any]) -> list[tuple[str, str]]:
    meta, s = report["meta"], report["summary"]
    hdi = round(100 * (meta.get("hdi_prob") or 0.94))
    insufficient = s.get("insufficient_channels") or []
    return [
        ("Ngành", f"{meta.get('industry') or '—'} › {meta.get('subindustry') or '—'}"),
        ("Dữ liệu huấn luyện", f"{meta.get('date_from') or '—'} → {meta.get('date_to') or '—'}"),
        ("Đơn vị tiền", meta.get("currency") or "—"),
        ("Doanh thu nhờ quảng cáo", band(s.get("revenue_from_ads_pct"), 1, "%")),
        ("ROI tổng", band(s.get("roi_total"), 2)),
        ("Kênh thiếu bằng chứng", f"{len(insufficient)} / {s.get('total_channels', 0)}" + (f": {', '.join(insufficient)}" if insufficient else "")),
        ("Khoảng tin cậy", f"HDI {hdi}% (số trong ngoặc là cận dưới–cận trên)"),
    ]


def _roi_table(fig: Figure, rows: list[dict[str, Any]], top: float) -> None:
    ax = fig.add_axes((0.07, 0.08, 0.86, top - 0.08))
    ax.axis("off")
    shown = rows[:MAX_TABLE_ROWS]
    cells = [[r["name"] + (" (gộp)" if r.get("group") else ""), band(r.get("roi")), band(r.get("mroi")),
              band(r.get("contribution_pct"), 1, "%"), fmt(r.get("p_gt_1"), 2),
              "Thiếu" if r.get("evidence") == "insufficient" else "Đủ"] for r in shown]
    if not cells:
        ax.text(0, 1, "Chưa có bảng ROI.", va="top", color=MUTED)
        return
    table = ax.table(cellText=cells, colLabels=["Kênh", "ROI", "ROI biên", "Đóng góp", "P(ROI>1)", "Bằng chứng"],
                     colWidths=[0.19, 0.2, 0.2, 0.18, 0.1, 0.13], loc="upper left", cellLoc="left")
    table.auto_set_font_size(False)
    table.set_fontsize(7.5)
    table.scale(1, 1.5)
    for (row, _), cell in table.get_celld().items():
        cell.set_edgecolor("#e5e7eb")
        if row == 0:
            cell.set_text_props(weight="bold")
            cell.set_facecolor("#f3f4f6")
        elif shown[row - 1].get("evidence") == "insufficient":
            cell.set_text_props(color=MUTED)
    if len(rows) > len(shown):
        ax.text(0, 0, f"… và {len(rows) - len(shown)} kênh khác (xem trên web).", color=MUTED)


def summary_page(report: dict[str, Any], page_no: int) -> Figure:
    fig = _page("Báo cáo Marketing Mix Modeling", report, page_no)
    y = 0.9
    if not report["meta"].get("reliable", True):
        fig.text(0.07, y, "KẾT QUẢ CHƯA ĐÁNG TIN: chẩn đoán lần fit không đạt một số ngưỡng. Đừng dùng để ra quyết định.",
                 fontsize=9, weight="bold", color=WARN, wrap=True)
        y -= 0.035
    for label, value in _summary_lines(report):
        fig.text(0.07, y, label, color=MUTED)
        fig.text(0.34, y, value, color=INK, wrap=True)
        y -= 0.026
    fig.text(0.07, y - 0.015, "ROI theo kênh", fontsize=11, weight="bold", color=INK)
    fig.text(0.07, y - 0.035, "ROI và ROI biên tính trên toàn bộ dữ liệu huấn luyện; đóng góp theo giai đoạn đã chọn.", fontsize=8, color=MUTED)
    _roi_table(fig, report["roi"], y - 0.045)
    return fig


def _dates(values: list[str]) -> list[date]:
    return [date.fromisoformat(v) for v in values]


def fit_page(report: dict[str, Any], page_no: int) -> Figure:
    fig = _page("Mô hình khớp với thực tế", report, page_no)
    data = report["fit_vs_actual"]
    points = data.get("points") or []
    ax = fig.add_axes((0.1, 0.55, 0.83, 0.34))
    if points:
        x = _dates([p["date"] for p in points])
        if points[0].get("pred_low") is not None:
            ax.fill_between(x, [p["pred_low"] for p in points], [p["pred_high"] for p in points], color="#bcd3ea", alpha=0.6, lw=0, label="Dải dự đoán")
        ax.plot(x, [p["actual"] for p in points], color=INK, lw=0.8, label="Thực tế")
        ax.plot(x, [p["pred_mean"] for p in points], color=SERIES_COLORS[0], lw=1, label="Mô hình")
        ax.legend(loc="upper left", fontsize=8, frameon=False)
        locator = AutoDateLocator()
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(ConciseDateFormatter(locator, formats=DATE_FORMATS, zero_formats=DATE_ZERO_FORMATS, offset_formats=DATE_OFFSET_FORMATS))
    _style(ax, "Doanh thu theo ngày")
    coverage = data.get("coverage")
    note = f"Tỷ lệ ngày thực tế nằm trong dải dự đoán: {fmt(100 * coverage, 1)}%." if coverage is not None else "Lần fit này không lưu dải dự đoán."
    fig.text(0.1, 0.51, note, color=MUTED)
    decomposition_chart(fig, report, (0.1, 0.1, 0.83, 0.33))
    return fig


def _style(ax: Any, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=10, color=INK)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=7.5, colors=MUTED)
    ax.yaxis.set_major_formatter(lambda v, _: tick(v))
    ax.grid(axis="y", color="#eef0f2", lw=0.6)


def decomposition_chart(fig: Figure, report: dict[str, Any], rect: tuple[float, float, float, float]) -> None:
    decomp = report["decomposition"]
    weeks = decomp.get("weeks") or []
    ax = fig.add_axes(rect)
    _style(ax, "Doanh thu tách theo thành phần, theo tuần")
    if not weeks:
        return
    names = {c["id"]: (c["name"], color_of(i)) for i, c in enumerate(report["meta"].get("channels") or [])}
    x = _dates([w["week"] for w in weeks])
    bottom = [0.0] * len(weeks)
    for comp in decomp.get("components") or []:
        label, color = COMPONENTS.get(comp) or names.get(comp, (comp, MUTED))
        values = [w[comp] if comp in COMPONENTS else w["channels"].get(comp, 0.0) for w in weeks]
        ax.bar(x, values, bottom=bottom, width=6, color=color, label=label, lw=0)
        bottom = [b + v for b, v in zip(bottom, values)]
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=4, fontsize=7.5, frameon=False)


def curves_pages(report: dict[str, Any], first_page_no: int) -> list[Figure]:
    curves = report["response_curves"]
    pages = []
    for start in range(0, len(curves), CURVES_PER_PAGE):
        fig = _page("Đường đáp ứng theo chi tiêu (mỗi ngày)", report, first_page_no + len(pages))
        for slot, c in enumerate(curves[start:start + CURVES_PER_PAGE]):
            row, col = divmod(slot, 2)
            ax = fig.add_axes((0.1 + col * 0.45, 0.66 - row * 0.29, 0.36, 0.22))
            _curve(ax, c)
        fig.text(0.07, 0.915, "Điểm tròn: mức chi tiêu hiện tại. Vùng tô: khoảng tin cậy. Kênh thiếu bằng chứng vẽ nét đứt.", fontsize=8, color=MUTED)
        pages.append(fig)
    return pages


def _curve(ax: Any, c: dict[str, Any]) -> None:
    color = color_of(c.get("index", 0))
    pts = c.get("curve") or []
    spend = [p["spend"] for p in pts]
    ax.fill_between(spend, [p["low"] for p in pts], [p["high"] for p in pts], color=color, alpha=0.18, lw=0)
    ax.plot(spend, [p["mean"] for p in pts], color=color, lw=1.2, ls="--" if c.get("evidence") == "insufficient" else "-")
    ax.plot([c["current_spend"]], [c["current_response"]], "o", color=color, ms=4)
    _style(ax, c["name"])
    ax.xaxis.set_major_formatter(lambda v, _: tick(v))
    ax.set_xlabel(f"Chi tiêu · ROI biên {band(c.get('mroi'))}", fontsize=7.5, color=MUTED)


def render_report_pdf(report: dict[str, Any]) -> bytes:
    import matplotlib

    buffer = io.BytesIO()
    with matplotlib.rc_context(FONT):
        figures = [summary_page(report, 1), fit_page(report, 2)]
        figures += curves_pages(report, len(figures) + 1)
        meta = report["meta"]
        info = {"Title": f"Báo cáo MMM, {meta.get('company') or meta.get('project_name') or ''}, lần fit #{meta.get('number')}", "Creator": "BayesMix"}
        with PdfPages(buffer, metadata=info) as pdf:
            for fig in figures:
                pdf.savefig(fig)
    return buffer.getvalue()
