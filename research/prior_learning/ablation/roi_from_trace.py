"""Tính ROI từng kênh từ trace của notebook baseline cho ablation Hill (Nhật ký D45). Không fit lại.

ROI (kỳ train trước gốc dự báo) = tổng đóng góp của kênh / tổng chi tiêu của kênh, tính trên từng mẫu posterior:
    đóng góp_t = beta * Hill(adstock(x_t / x_scale); K, s) * y_scale

Script lấy code đọc dữ liệu, chọn kênh và co giãn TRỰC TIẾP từ notebook (không viết lại), nên cùng chuỗi,
cùng kênh, cùng cách scale với lúc fit. Không cần PyMC; cần pandas, numpy, và xarray hoặc h5py để đọc .nc.

Cách dùng: điền NB_PATH và RUN_DIRS rồi chạy  python roi_from_trace.py
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

# ===== CẤU HÌNH =====
NB_PATH = Path(r"C:\Users\Admin\Downloads\baseline_7_doanh_nghiep.ipynb")   # <<< ĐIỀN: notebook đã dùng để fit (đã điền TRAIN_DIR, VAL_DIR)
RUN_DIRS = [                                               # <<< ĐIỀN: thư mục kết quả của 4 lần chạy
    Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7"),
    Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7__s-1.0__scale-max"),
    Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7__s-free__scale-p95"),
    Path(r"C:\Users\Admin\Downloads\MMM\data\outputs\baseline_7__s-1.0__scale-p95"),
]
OUT_CSV = Path(r"C:\Users\Admin\Downloads\MMM\research\prior_learning\outputs\ablation_roi.csv")
HDI_PROB = 0.94
# ====================


def _cells(nb_path: Path) -> list[str]:
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    return ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def _pick(cells: list[str], marker: str) -> str:
    hit = [c for c in cells if marker in c]
    if len(hit) != 1:
        raise RuntimeError(f"Tìm thấy {len(hit)} ô chứa '{marker}' trong notebook (cần đúng 1)")
    return hit[0]


def _only_defs(src: str, names: set[str]) -> str:
    """Lấy riêng các hàm và hằng cần dùng từ ô mô hình, để không phải import PyMC."""
    tree = ast.parse(src)
    keep = [n for n in tree.body
            if (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(getattr(t, "id", None) in names for t in n.targets))]
    return ast.unparse(ast.Module(body=keep, type_ignores=[]))


def load_notebook_env(nb_path: Path) -> dict:
    cells = _cells(nb_path)
    g: dict = {"np": np, "pd": pd, "Path": Path, "__name__": "nb"}
    exec(_pick(cells, "# ===== CẤU HÌNH"), g)
    g["print"] = lambda *a, **k: None          # tắt bản in của notebook khi dựng dữ liệu
    exec(_pick(cells, "def find_file("), g)
    exec(_pick(cells, "def build_frame("), g)
    exec(_pick(cells, "def origins_for("), g)
    exec(_only_defs(_pick(cells, "def prepare("), {"prepare", "lag_matrix", "HILL_EPS"}), g)
    del g["print"]
    return g


def parse_run(run_dir: Path) -> tuple[str, str]:
    m = re.search(r"__s-([^_]+)__scale-([a-z0-9]+)", run_dir.name)
    return (m.group(1), m.group(2)) if m else ("free", "max")


def read_posterior(path: Path, names: list[str]) -> dict[str, np.ndarray]:
    try:
        import xarray as xr
        with xr.open_dataset(path) as ds:
            return {n: ds[n].values for n in names if n in ds}
    except ImportError:
        import h5py
        with h5py.File(path, "r") as f:
            return {n: f[n][()] for n in names if n in f}


def hdi(x: np.ndarray, prob: float = HDI_PROB) -> tuple[float, float]:
    x = np.sort(x); n = len(x); m = int(np.ceil(prob * n))
    i = int(np.argmin(x[m - 1:] - x[: n - m + 1]))
    return float(x[i]), float(x[i + m - 1])


def roi_draws(g: dict, d: dict, post: dict, c: int, s_fixed: float | None) -> np.ndarray:
    origin = d["origin"]
    lam = post["lam"].reshape(-1, post["lam"].shape[-1])[:, c]
    K = post["K"].reshape(-1, post["K"].shape[-1])[:, c]
    beta = post["beta"].reshape(-1, post["beta"].shape[-1])[:, c]
    s = post["s"].reshape(-1, post["s"].shape[-1])[:, c] if "s" in post else np.full_like(lam, s_fixed)
    lagm = g["lag_matrix"](d["Xs"][:, c])[:origin]                      # (T_train, L)
    L = lagm.shape[1]
    w = lam[:, None] ** np.arange(L)[None, :]
    w = w / w.sum(axis=1, keepdims=True)                                # (n, L)
    ad = np.maximum(lagm @ w.T, g.get("HILL_EPS", 1e-6))                # (T_train, n)
    h = ad ** s / (ad ** s + K ** s)
    contrib = beta * h.sum(axis=0) * d["y_scale"]
    spend = float(d["X"][:origin, c].sum())
    return contrib / spend if spend > 0 else np.full_like(contrib, np.nan)


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", help="thư mục kết quả cần tính ROI (mặc định: RUN_DIRS)")
    ap.add_argument("--out", help="file CSV đầu ra (mặc định: OUT_CSV)")
    ap.add_argument("--nb", help="notebook dùng để nạp dữ liệu (mặc định: NB_PATH)")
    a = ap.parse_args()
    global RUN_DIRS, OUT_CSV
    RUN_DIRS = [Path(x) for x in a.runs] if a.runs else RUN_DIRS
    OUT_CSV = Path(a.out) if a.out else OUT_CSV
    g = load_notebook_env(Path(a.nb) if a.nb else NB_PATH)
    FR, SERIES = g["FR"], g["SERIES"]
    by_prefix = {k[:8]: k for k in SERIES}
    rows = []
    for run in RUN_DIRS:
        hill_s, scale = parse_run(run)
        g["HILL_S"], g["SPEND_SCALE"] = (hill_s if hill_s == "free" else float(hill_s)), scale
        s_fixed = None if hill_s == "free" else float(hill_s)
        traces = sorted((run / "trace").glob("idata_*_o*_media.nc"))
        if not traces:
            print(f"CẢNH BÁO: không có trace trong {run / 'trace'}")
        for tp in traces:
            m = re.match(r"idata_([0-9a-f]{8})_o(\d+)_media\.nc", tp.name)
            if not m or m.group(1) not in by_prefix:
                print(f"Bỏ qua {tp.name}: không khớp chuỗi trong SERIES")
                continue
            sid, origin = by_prefix[m.group(1)], int(m.group(2))
            f = FR[sid]
            labels = dict(g["origins_for"](f))
            d = g["prepare"](f, origin)
            post = read_posterior(tp, ["lam", "K", "s", "beta"])
            for c, ch in enumerate(f["channels"]):
                r = roi_draws(g, d, post, c, s_fixed)
                lo, hi = hdi(r[np.isfinite(r)])
                med = float(np.nanmedian(r))
                rows.append(dict(run=run.name, hill_s=hill_s, spend_scale=scale, sid=sid[:8], origin=origin,
                                 label=labels.get(origin, ""), channel=ch.replace("_spend", ""),
                                 roi_median=med, roi_hdi_low=lo, roi_hdi_high=hi,
                                 roi_hdi_width_rel=(hi - lo) / med if med > 0 else np.nan))
    out = pd.DataFrame(rows)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"Ghi {len(out)} dòng vào {OUT_CSV.resolve()}")
    if len(out):
        print(out[out["label"] == "val"].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
