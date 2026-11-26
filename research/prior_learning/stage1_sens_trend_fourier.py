"""Độ nhạy theo khoảng cách nút xu hướng và bậc Fourier (chỉ để kiểm tra, không đổi bản chính).

Chạy đúng stage1_fit_custom.py nhưng thay ba giá trị cứng của notebook:
  TREND_NODE_DAYS = 120 (ô cấu hình), fourier(t, 365.25, 3) và fourier(t, 7, 2) (ô mô hình).
Không sửa file nào có sẵn. Kết quả ghi vào outputs/stage1/<tag>/<company_id>/.

Ví dụ:
  python stage1_sens_trend_fourier.py <company_id> --node-gap 60 --tag sens_node60 --target-accept 0.99 --draws 1000
  python stage1_sens_trend_fourier.py <company_id> --k-year 5 --tag sens_ky5 --target-accept 0.99 --draws 1000
Tham số không nêu thì giữ giá trị của bản chính (120, 3, 2).
"""
import sys

import stage1_fit_custom as s

NODE_GAP, K_YEAR, K_WEEK = 120, 3, 2
_CFG_OLD = "L_MAX, TREND_NODE_DAYS = 28, 120"
_Y_OLD, _W_OLD = "fourier(t, 365.25, 3)", "fourier(t, 7, 2)"


def _patched_pick_factory(orig):
    def _pick(cells, marker):
        src = orig(cells, marker)
        if marker == "# ===== CẤU HÌNH":
            if _CFG_OLD not in src:
                raise SystemExit("không tìm thấy dòng cấu hình L_MAX, TREND_NODE_DAYS trong notebook")
            src = src.replace(_CFG_OLD, f"L_MAX, TREND_NODE_DAYS = 28, {NODE_GAP}")
        if marker == "def prepare(":
            if _Y_OLD not in src or _W_OLD not in src:
                raise SystemExit("không tìm thấy lệnh fourier(...) trong ô mô hình của notebook")
            src = src.replace(_Y_OLD, f"fourier(t, 365.25, {K_YEAR})").replace(_W_OLD, f"fourier(t, 7, {K_WEEK})")
        return src
    return _pick


def _take(args, flag, default):
    if flag not in args:
        return default
    i = args.index(flag)
    v = int(args[i + 1])
    del args[i:i + 2]
    return v


if __name__ == "__main__":
    args = sys.argv[1:]
    NODE_GAP = _take(args, "--node-gap", NODE_GAP)
    K_YEAR = _take(args, "--k-year", K_YEAR)
    K_WEEK = _take(args, "--k-week", K_WEEK)
    sys.argv = [sys.argv[0]] + args
    s._pick = _patched_pick_factory(s._pick)
    print(f"[sens] node_gap = {NODE_GAP}, k_year = {K_YEAR}, k_week = {K_WEEK}")
    s.main()
