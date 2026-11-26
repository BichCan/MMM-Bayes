"""So sánh mô hình hoàn thiện (cấu trúc đầy đủ, bản chính) với các mô hình đối chứng, cho mục 5.2 của khóa luận.

Cơ sở: BDA3 (Gelman và cộng sự 2013, mục 5.4–5.5) — mô hình phân cấp được so với hai trường hợp riêng của nó:
không gộp (τ = ∞) và gộp hết (τ = 0); kèm tiên nghiệm mặc định của ứng dụng và cấu trúc chỉ có kênh (D55).

Mọi đối chứng dùng cùng thước đo và cùng cặp như LOCO bản chính (stage2_meta.run_loco, docs/model/prior-learning.md mục 7.1):
  lpd   = log ∫ L_i(θ) q(θ) dθ, với L_i = p_post / p_prior (stage2_lik), q = phân phối dự đoán cho công ty mới;
  độ phủ và độ rộng của khoảng 94% theo xấp xỉ chuẩn, như bản chính.

Đối chứng "không gộp" tính ở đây, KHÔNG cần fit: q = tiên nghiệm ngầm ROI của giai đoạn 1 cho chính cặp đó
(roi_prior_draws.csv), tức điều công ty mới nhận được nếu chỉ chạy giai đoạn 1, không mượn thông tin công ty khác.
Vì L_i = p_post / p_prior nên lpd của đối chứng này ≈ 0 (chỉ lệch do kẹp và sai số GMM): lpd_learned > 0 nghĩa là
tiên nghiệm học được dự đoán tốt hơn không gộp.

Các đối chứng khác đọc từ kết quả đã có:
  tiên nghiệm mặc định : cột *_default trong loco_pairs.csv của bản chính
  chỉ có kênh          : reports/stage2_structure/structure_channel_only/compare_with_main.csv
  gộp hết              : reports/stage2_structure/structure_pooled/compare_with_main.csv (chạy theo docs/model/huong_dan_so_sanh_mo_hinh.md)
Đối chứng nào chưa có kết quả thì bảng ghi "chưa chạy".

Chạy trên máy cá nhân (env bayes, thư mục research/prior_learning; cần outputs/stage1/main_custom và
outputs/stage2/main/loco/loco_pairs.csv):
  python compare_final_model.py
Đầu ra: <repo>/reports/final_comparison/{nopool_pairs.csv, comparison_table.csv, by_channel.csv, summary.json}
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from data_io import HERE, load_config
from stage2_lik import lik_params_cached, load_pairs, loglik_np

HDI_Z = 1.881
REPO = HERE.parents[1]
STRUCT = REPO / "reports" / "stage2_structure"
OUT = REPO / "reports" / "final_comparison"


def log_mean_exp(a: np.ndarray) -> float:
    m = float(np.max(a))
    return float(np.log(np.mean(np.exp(a - m))) + m)


def data_only_normal(P: dict) -> tuple[float, float]:
    """(yhat, s²): log ROI 'chỉ từ dữ liệu' theo xấp xỉ chuẩn, giống run_loco; NaN nếu posterior không hẹp hơn prior."""
    prec = 1 / P["post_var"] - 1 / P["prior_var"]
    if prec <= 0:
        return np.nan, np.nan
    s2 = 1 / prec
    return s2 * (P["post_mean"] / P["post_var"] - P["prior_mean"] / P["prior_var"]), s2


def nopool_metrics(prior_log: np.ndarray, P: dict) -> dict:
    """Đối chứng không gộp: q = mẫu tiên nghiệm ngầm giai đoạn 1 của chính cặp."""
    yhat, s2 = data_only_normal(P)
    half = HDI_Z * np.sqrt(np.var(prior_log) + s2)
    covered = bool(abs(yhat - np.mean(prior_log)) <= half) if np.isfinite(yhat) else None
    return dict(lpd_nopool=log_mean_exp(loglik_np(prior_log, P)), covered_nopool=covered, width_nopool=float(2 * half))


def nopool_table(stage1_dir: Path, cache: Path, o: dict, main_pairs: pd.DataFrame) -> pd.DataFrame:
    df, params = lik_params_cached(stage1_dir, cache, o["roi_floor"], o["gmm_kmax"], o["clamp_prior_quantiles"])
    _, _, prior = load_pairs(stage1_dir, o["roi_floor"])
    idx = {(c, ch): i for i, (c, ch) in enumerate(zip(df["cid"], df["channel"]))}
    rows = []
    for _, r in main_pairs.iterrows():
        i = idx.get((r["cid"], r["channel"]))
        if i is None:
            raise SystemExit(f"không tìm thấy cặp {r['cid']} × {r['channel']} trong giai đoạn 1")
        rows.append(dict(cid=r["cid"], channel=r["channel"], **nopool_metrics(prior[i], params[i])))
    return main_pairs.merge(pd.DataFrame(rows), on=["cid", "channel"])


def _cov(s: pd.Series) -> float:
    s = s.dropna().astype(bool)
    return float(s.mean()) if len(s) else float("nan")


def row(name: str, question: str, m: pd.DataFrame, lpd_diff: pd.Series, cov_alt: pd.Series, wid_alt: pd.Series,
        cov_full: pd.Series, wid_full: pd.Series, note: str = "") -> dict:
    """lpd_diff = lpd(đầy đủ) − lpd(đối chứng) theo cặp: > 0 nghĩa là mô hình hoàn thiện tốt hơn."""
    return dict(doi_chung=name, cau_hoi=question, n_cap=int(len(m)), n_cong_ty=int(m["cid"].nunique()),
                lpd_diff_mean=round(float(lpd_diff.mean()), 4), lpd_diff_median=round(float(lpd_diff.median()), 4),
                ty_le_cap_day_du_tot_hon=round(float((lpd_diff > 0).mean()), 4),
                do_phu_day_du=round(_cov(cov_full), 4), do_phu_doi_chung=round(_cov(cov_alt), 4),
                do_rong_day_du_trung_vi=round(float(wid_full.median()), 3),
                do_rong_doi_chung_trung_vi=round(float(wid_alt.median()), 3), ghi_chu=note)


def structure_row(variant: str, name: str, question: str) -> dict:
    f = STRUCT / variant / "compare_with_main.csv"
    if not f.exists():
        return dict(doi_chung=name, cau_hoi=question, ghi_chu=f"chưa chạy (thiếu {variant}/compare_with_main.csv)")
    m = pd.read_csv(f)
    v = m[m["d17_both"].astype(bool)]
    s = json.loads((STRUCT / variant / "summary.json").read_text(encoding="utf-8"))
    return row(name, question, v, v["lpd_full_minus_alt"], v["covered_learned_alt"], v["width_learned_alt"],
               v["covered_learned_full"], v["width_learned_full"],
               f"chỉ các cặp cả hai đạt D17; đối chứng đạt D17 ở {s['d17_pass']}/{s['n_companies']} công ty")


def build(m: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    ok = m[m["d17_pass"].astype(bool)]
    rows = [
        row("Không gộp (tiên nghiệm ngầm giai đoạn 1)", "Phân cấp có giúp so với để mỗi công ty tự học không",
            ok, ok["lpd_learned"] - ok["lpd_nopool"], ok["covered_nopool"], ok["width_nopool"],
            ok["covered_learned"], ok["width_learned"], "các cặp có LOCO bản chính đạt D17"),
        row("Tiên nghiệm mặc định của ứng dụng", "Tiên nghiệm học được có hơn tiên nghiệm đặt tay không",
            ok, ok["lpd_learned"] - ok["lpd_default"], ok["covered_default"], ok["width_default"],
            ok["covered_learned"], ok["width_learned"], "các cặp có LOCO bản chính đạt D17"),
        structure_row("structure_pooled", "Gộp hết (một ROI chung)", "Có cần phân biệt kênh, ngành, công ty không"),
        structure_row("structure_channel_only", "Chỉ có tầng kênh", "Tầng ngành, ô và công ty có giúp không"),
    ]
    table = pd.DataFrame(rows)
    by = ok.assign(d=ok["lpd_learned"] - ok["lpd_nopool"]).groupby("channel").agg(
        n=("cid", "size"), lpd_full_minus_nopool_mean=("d", "mean"),
        cover_full=("covered_learned", _cov), cover_nopool=("covered_nopool", _cov), cover_default=("covered_default", _cov),
        width_full=("width_learned", "median"), width_nopool=("width_nopool", "median"),
        width_default=("width_default", "median"))
    summ = dict(n_pairs_main=int(len(m)), n_pairs_d17=int(len(ok)),
                lpd_nopool_abs_median=round(float(ok["lpd_nopool"].abs().median()), 4),
                note="lpd_nopool ≈ 0 theo cấu tạo (L = p_post / p_prior); |lpd_nopool| lớn ở cặp nào là dấu hiệu GMM/kẹp lệch ở cặp đó",
                table=table.to_dict("records"))
    return table, by, summ


def main() -> None:
    cfg = load_config()
    o = cfg["stage2"]
    root = HERE / cfg["outputs_dir"]
    mp = root / "stage2" / "main" / "loco" / "loco_pairs.csv"
    if not mp.exists():
        raise SystemExit(f"thiếu {mp}: cần kết quả LOCO bản chính (stage2_meta.py --mode loco)")
    print("[1/2] Tính đối chứng không gộp trên các cặp LOCO bản chính", flush=True)
    m = nopool_table(root / "stage1" / "main_custom", root / "stage2" / "_lik_cache_main_custom.npz", o, pd.read_csv(mp))
    print("[2/2] Ghép các đối chứng", flush=True)
    table, by, summ = build(m)
    OUT.mkdir(parents=True, exist_ok=True)
    m.to_csv(OUT / "nopool_pairs.csv", index=False)
    table.to_csv(OUT / "comparison_table.csv", index=False, encoding="utf-8-sig")
    by.to_csv(OUT / "by_channel.csv", encoding="utf-8-sig")
    (OUT / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=2), encoding="utf-8")
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(table.drop(columns=["cau_hoi"]).to_string(index=False))
        print(by.round(3).to_string())
    print(f"\nĐã ghi {OUT}")


if __name__ == "__main__":
    main()
