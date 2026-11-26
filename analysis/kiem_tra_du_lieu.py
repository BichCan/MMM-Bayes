"""
Kiểm tra số liệu cho mục 3.3.1 (nhận xét CL1 và CL2), dùng đúng 28 chuỗi
và đúng các kênh mà notebook loc_chuoi_du_dieu_kien.ipynb đã chọn.

Cách chạy (từ thư mục MMM):
    python kiem_tra_du_lieu.py data/raw/conjura_mmm_data_cleaned.csv data/outputs/series_screening/series_eligibility.csv
"""
import sys
import pandas as pd

TEST_DAYS, VAL_DAYS = 180, 90           # giống notebook / split_data_anchored.py

raw = pd.read_csv(sys.argv[1], low_memory=False)
raw.columns = raw.columns.str.strip().str.lower()
raw["date_day"] = pd.to_datetime(raw["date_day"])
raw["y"] = raw["all_purchases_original_price"] - raw["all_purchases_gross_discount"]

el = pd.read_csv(sys.argv[2], index_col=0)
el = el[el["pass_AB"].astype(bool) & el["vertical_ok"].astype(bool)]
print(f"Số chuỗi: {len(el)} | theo ngành: {el['vertical'].value_counts().to_dict()}")

rows = []
for sid, info in el.iterrows():
    g = raw[raw["mmm_timeseries_id"] == sid].sort_values("date_day")
    mx = g["date_day"].max()
    v0 = mx - pd.Timedelta(days=TEST_DAYS) - pd.Timedelta(days=VAL_DAYS)
    tr = g[g["date_day"] < v0]
    used = [c for c in str(info["usable"]).split(",") if c]
    y = tr["y"]
    r = dict(sid=sid, vertical=info["vertical"], n_train=len(tr), n_channels=len(used),
             median_over_max=y[y > 0].median() / y.max(),
             days_over_half_max=int((y / y.max() > 0.5).sum()))
    nb = nw = z = 0
    for c in used:
        s = tr[c].reset_index(drop=True)
        first = s.first_valid_index()
        if first is None:
            continue
        nb += int(s.iloc[:first].isna().sum())
        nw += int(s.iloc[first:].isna().sum())
        z += int((s == 0).sum())
    r.update(na_before_first=nb, na_within=nw, zero_days=z,
             cells=len(tr) * len(used))
    rows.append(r)

st = pd.DataFrame(rows)
st.to_csv("ket_qua_kiem_tra.csv", index=False)

print("\n[CL1] Trung vị / max doanh thu trên tập huấn luyện:")
print(st["median_over_max"].describe().round(3).to_string())
print(f"Số ngày > 0,5 max: từ {st['days_over_half_max'].min()} đến {st['days_over_half_max'].max()} ngày mỗi chuỗi")

cells = st["cells"].sum()
print(f"\n[CL2] Các kênh được dùng, tập huấn luyện ({cells:,} ô):")
print(f"  Trống TRƯỚC ngày đầu tiên kênh có dữ liệu: {st['na_before_first'].sum():,}")
print(f"  Trống SAU ngày đó (giữa chuỗi):            {st['na_within'].sum():,}")
print(f"  Bằng 0 thật sự:                             {st['zero_days'].sum():,}")
print(f"  Số chuỗi có ô trống trước ngày đầu tiên:    {(st['na_before_first'] > 0).sum()}")
print("\nChi tiết từng chuỗi: ket_qua_kiem_tra.csv")
