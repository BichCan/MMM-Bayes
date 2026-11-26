"""Độ nhạy theo độ dài adstock L_MAX (chỉ để kiểm tra, không đổi bản chính).

Chạy đúng stage1_fit_custom.py nhưng thay L_MAX = 28 của notebook bằng giá trị cho trước.
Không sửa file nào có sẵn. Kết quả ghi vào outputs/stage1/<tag>/<company_id>/ (tag nên có L, ví dụ sens_L14).

Cách dùng (cấu hình giống bản chính: target_accept 0,99, 1000 mẫu):
  python stage1_sens_lmax.py 2d84710b... --lmax 14 --tag sens_L14 --target-accept 0.99 --draws 1000

Toàn bộ logic nằm trong khối __main__: trên Windows các tiến trình con của PyMC (multiprocess sampling)
nạp lại file này, nên phần đầu file không được đọc tham số hay thoát.
"""
import sys

import stage1_fit_custom as s

LMAX = 28   # giá trị thật được gán trong khối __main__


def _patched_pick_factory(orig):
    def _pick(cells, marker):
        src = orig(cells, marker)
        if marker == "def prepare(":
            # ô mô hình chứa lag_matrix/adstock_geo có L=L_MAX làm giá trị mặc định: gán trước khi định nghĩa hàm
            return f"L_MAX = {LMAX}\n" + src
        return src
    return _pick


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--lmax" not in args:
        raise SystemExit("thiếu --lmax")
    i = args.index("--lmax")
    LMAX = int(args[i + 1])
    del args[i:i + 2]
    sys.argv = [sys.argv[0]] + args
    s._pick = _patched_pick_factory(s._pick)
    print(f"[sens] L_MAX = {LMAX}")
    s.main()
