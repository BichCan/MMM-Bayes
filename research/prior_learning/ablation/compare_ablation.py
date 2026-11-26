"""In bảng so sánh 4 cấu hình ablation Hill theo quy tắc chọn viết trước (Nhật ký D45).

Đầu vào: baseline_outputs.csv trong mỗi thư mục chạy, và ablation_roi.csv do roi_from_trace.py tạo.
Script chỉ tính và in; quyết định cuối do người dùng chốt.

Quy tắc (D45): Lọc theo D17 -> Chặn theo dự báo (D37) -> Chính: nhận dạng và độ rộng HDI của ROI
-> Hòa: chọn s = 1 và scale max -> Báo cáo ROI thay đổi so với H0.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# ===== CẤU HÌNH =====
RUN_DIRS = {                                   # <<< ĐIỀN: nhãn -> thư mục kết quả; nhãn H0 là mốc so sánh
    "H0 (s tự do, max)": Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7"),
    "H1 (s=1, max)": Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7__s-1.0__scale-max"),
    "H0 + p95": Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7__s-free__scale-p95"),
    "H1 + p95": Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7__s-1.0__scale-p95"),
}
ROI_CSV = Path(r"C:\Users\Admin\Downloads\MMM\research\prior_learning\outputs\ablation_roi.csv")
D17_MIN_PASS = 0.5     # "đa số lần fit": tỷ lệ đạt D17 phải LỚN HƠN 0,5
CRPS_TOL = 0.0         # D37: "không tệ hơn baseline"; D37 chưa đặt mức chênh cho phép nên mặc định 0
COV_TOL = 0.0          # D37: độ phủ 80% và 94% không xấu đi
# ====================

H0 = next(iter(RUN_DIRS))
RHAT_VARS = ("intercept", "lam", "K", "s", "beta", "sigma_rel")


def exact_rhat(run: Path) -> dict[tuple[str, int], float]:
    """R-hat không làm tròn, tính lại từ trace (az.summary làm tròn 2 chữ số nên 1,005 hiện thành 1,01)."""
    import arviz as az
    import xarray as xr
    out = {}
    for f in sorted((run / "trace").glob("idata_*_o*_media.nc")):
        _, pref, o, _ = f.stem.split("_")
        with xr.open_dataset(f) as ds:
            r = az.rhat(ds[[v for v in RHAT_VARS if v in ds]])
            out[(pref, int(o[1:]))] = float(max(r[v].max() for v in r.data_vars))
    return out


def d17_exact(df: pd.DataFrame, run: Path) -> pd.Series:
    """D17 với R-hat không làm tròn: R-hat < 1,01, ESS bulk và tail >= 400, 0 divergence."""
    dg = df[(df["nhom"] == "diagnostics") & df["kenh"].isna()].pivot_table(
        index=["sid", "origin"], columns="ten", values="gia_tri", aggfunc="first")
    rh = exact_rhat(run)
    dg["rhat_exact"] = [rh.get((s[:8], int(o)), np.nan) for s, o in dg.index]
    return ((dg["rhat_exact"] < 1.01) & (dg["min_ess_bulk"] >= 400)
            & (dg["min_ess_tail"] >= 400) & (dg["divergences"] == 0)).astype(float)


def summarize(name: str, run: Path, roi: pd.DataFrame) -> dict:
    df = pd.read_csv(run / "baseline_outputs.csv")
    df = df[df["model"] == "media"]
    diag = d17_exact(df, run).rename("gia_tri").to_frame()
    fc = df[df["nhom"] == "du_bao_cua_so"].pivot_table(index=["sid", "origin"], columns="ten", values="gia_tri")
    fl = df[df["nhom"] == "co_nhan_dang_yeu"]
    near = fl[fl["chi_so"] == "gan_nhu_trung_prior"]
    r = roi[roi["run"] == run.name]
    out = dict(cau_hinh=name, so_lan_fit=len(diag), ty_le_dat_D17=diag["gia_tri"].mean(),
               divergence_tong=df[(df["nhom"] == "diagnostics") & (df["ten"] == "divergences")]["gia_tri"].sum(),
               CRPS_rel_tb=fc["CRPS_rel"].mean(), cov80_tb=fc["cov80"].mean(), cov94_tb=fc["cov94"].mean())
    for base in ("beta", "K", "s"):
        x = near[near["ten"] == base]["gia_tri"]
        out[f"trung_prior_{base}"] = x.mean() if len(x) else np.nan
    for flag in ("beta_gan_0", "K_qua_nho", "lam_cham_bien"):
        x = fl[fl["chi_so"] == flag]["gia_tri"]
        out[flag] = x.mean() if len(x) else np.nan
    out["roi_hdi_rong_tuong_doi_trung_vi"] = r["roi_hdi_width_rel"].median() if len(r) else np.nan
    return out


def main() -> None:
    roi = pd.read_csv(ROI_CSV)
    tab = pd.DataFrame([summarize(k, v, roi) for k, v in RUN_DIRS.items()]).set_index("cau_hinh")
    base = tab.loc[H0]
    tab["1_loc_D17"] = tab["ty_le_dat_D17"] > D17_MIN_PASS
    tab["2_chan_du_bao"] = ((tab["CRPS_rel_tb"] <= base["CRPS_rel_tb"] + CRPS_TOL)
                           & (tab["cov80_tb"] >= base["cov80_tb"] - COV_TOL)
                           & (tab["cov94_tb"] >= base["cov94_tb"] - COV_TOL))
    tab.loc[H0, "2_chan_du_bao"] = True
    pd.set_option("display.width", 200, "display.max_columns", 30)
    print("== Bảng so sánh (tỷ lệ cờ = tỷ lệ cặp chuỗi × kênh × gốc bị gắn cờ) ==")
    print(tab.T.round(3).to_string())
    print("\nLưu ý: K và cờ K_qua_nho đo trên thang chi tiêu đã scale, nên không so trực tiếp giữa max và p95. "
          "H1 không có tham số s nên cột trung_prior_s để trống. So nhận dạng giữa các cấu hình chủ yếu bằng beta "
          "và độ rộng HDI của ROI (không phụ thuộc thang).")

    ok = tab[tab["1_loc_D17"] & tab["2_chan_du_bao"]]
    print(f"\n== Qua bước lọc và chặn: {list(ok.index) or 'không cấu hình nào'} ==")
    if len(ok):
        rank = ok[["trung_prior_beta", "roi_hdi_rong_tuong_doi_trung_vi"]].sort_values(
            ["trung_prior_beta", "roi_hdi_rong_tuong_doi_trung_vi"])
        print("Xếp theo tiêu chí chính (ít cờ beta trùng prior hơn, rồi HDI của ROI hẹp hơn):")
        print(rank.round(3).to_string())
        print("Nếu chênh lệch không rõ thì theo quy tắc hòa của D45: chọn s = 1 và scale max. "
              "D45 chưa đặt mức chênh tối thiểu, người dùng quyết.")

    print("\n== ROI thay đổi so với H0 (gốc val) ==")
    v = roi[roi["label"] == "val"]
    h0 = v[v["run"] == RUN_DIRS[H0].name].set_index(["sid", "channel"])
    for name, run in list(RUN_DIRS.items())[1:]:
        o = v[v["run"] == run.name].set_index(["sid", "channel"])
        j = h0.join(o, lsuffix="_H0", rsuffix="_moi", how="inner")
        if not len(j):
            continue
        j["ti_le_ROI"] = j["roi_median_moi"] / j["roi_median_H0"]
        j["ROI_H0_trong_HDI_moi"] = (j["roi_median_H0"] >= j["roi_hdi_low_moi"]) & (j["roi_median_H0"] <= j["roi_hdi_high_moi"])
        print(f"\n{name} so với {H0}:")
        print(j[["roi_median_H0", "roi_median_moi", "ti_le_ROI", "ROI_H0_trong_HDI_moi"]].round(3).to_string())


if __name__ == "__main__":
    main()
