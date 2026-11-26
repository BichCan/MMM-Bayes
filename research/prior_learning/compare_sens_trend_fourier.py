"""Gom kết quả độ nhạy xu hướng/Fourier (chỉ đọc, không fit). Chạy: python compare_sens_trend_fourier.py
Ghi outputs/stage1/sens_summary/trend_fourier_roi.csv và in bảng. Chỉ có ROI và chẩn đoán D17 vì stage 1 không xuất CRPS."""
import csv
import json
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).parent / "outputs" / "stage1"
IDS = ["2d84710b67b855c77053d82382d354f8", "672c53b9737cabcda47d2e2132db9239", "cbfad6a94039777963af80fff33d7502"]
TAGS = ["main_custom", "sens_node60", "sens_node240", "sens_ky2", "sens_ky5"]


def _q(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def main():
    rows = []
    for i in IDS:
        base = None
        print("=====", i[:8])
        for tag in TAGS:
            d = OUT / tag / i
            if not (d / "summary.json").exists():
                print(f"{tag:14s} THIẾU")
                continue
            s = json.load(open(d / "summary.json", encoding="utf-8"))
            dd = s["D17"]
            roi = defaultdict(list)
            for r in csv.DictReader(open(d / "roi_draws.csv", encoding="utf-8")):
                if r["kind"] == "posterior":
                    roi[r["channel"]].append(float(r["roi"]))
            med = {c: _q(v, 0.5) for c, v in roi.items()}
            if tag == "main_custom":
                base = med
            print(f"{tag:14s} rhat {dd['max_rhat']:.4f}  ess_bulk {dd['min_ess_bulk']:.0f}  div {dd['divergences']}  D17 {'đạt' if dd['pass'] else 'TRƯỢT'}")
            for c, m in med.items():
                lo, hi = _q(roi[c], 0.03), _q(roi[c], 0.97)
                dev = (m / base[c] - 1) * 100 if base and c in base and base[c] else float("nan")
                rows.append([i[:8], tag, c, round(m, 3), round(lo, 3), round(hi, 3), round(dev, 1),
                             round(dd["max_rhat"], 4), round(dd["min_ess_bulk"]), dd["divergences"], dd["pass"]])
                print(f"   {c:24s} {m:7.2f} [{lo:6.2f},{hi:7.2f}]  lệch bản chính {dev:+6.1f}%")
    out = OUT / "sens_summary"
    out.mkdir(exist_ok=True)
    with open(out / "trend_fourier_roi.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["company", "tag", "channel", "roi_median", "q03", "q97", "dev_vs_main_pct", "max_rhat", "min_ess_bulk", "divergences", "d17_pass"])
        w.writerows(rows)
    print("đã ghi", out / "trend_fourier_roi.csv")


if __name__ == "__main__":
    main()
