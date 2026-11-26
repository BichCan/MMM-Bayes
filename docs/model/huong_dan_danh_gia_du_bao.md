# Hướng dẫn chạy đánh giá dự báo trên tập test (mục 7.4)

So sánh dự báo của engine ứng dụng khi dùng **prior học được LOCO** (học từ 27 công ty kia) và **prior mặc định**
LogNormal(ln 2; 0,252), trên 6 công ty chọn trước trong `scripts/forecast_eval_companies.json` (2 công ty mỗi ngành, seed 2026).

Thứ tự bắt buộc: **val trước, test sau**. Tập test chỉ chạy một lần, sau khi kết quả val đã commit.
Fit cho val dùng train; fit cho test dùng train + val. Lần fit trượt D17 được chạy lại một lần với `--redo --draws 2000`;
vẫn trượt thì giữ nguyên kết quả và công ty đó bị loại khỏi dòng tổng hợp.

## Hai nơi chạy, không đụng file của nhau

| Nơi | Chạy gì | Ghi vào (chỉ nơi này ghi) |
|---|---|---|
| Máy cá nhân (env `bayes`) | `research/prior_learning/loco_prior_table.py`: 6 bảng prior LOCO, mỗi bảng khoảng 25 phút. Cần `research/prior_learning/outputs/` (không có trên GitHub) nên chỉ chạy được ở đây | `reports/loco_priors/` |
| Codespaces (env `bayes`) | `scripts/forecast_eval.py`: 24 lần fit engine (6 công ty × 2 prior × val, test), mỗi lần khoảng 5–10 phút | `reports/forecast_eval/` |

Vì mỗi nơi chỉ ghi một thư mục riêng, `git pull` không bao giờ xung đột.

## Bước 0. Máy cá nhân: đẩy code lên (PowerShell, thư mục `MMM`)

```powershell
git add scripts/forecast_eval.py scripts/compare_forecast_eval.py scripts/forecast_eval_companies.json research/prior_learning/loco_prior_table.py docs/model/huong_dan_danh_gia_du_bao.md
git commit -m "Danh gia du bao 7.4: script prior LOCO, du bao, so sanh"
git push
```

Đóng gói dữ liệu của 6 công ty (thư mục `data/` không lên GitHub):

```powershell
$ids = (Get-Content scripts\forecast_eval_companies.json -Raw | ConvertFrom-Json).companies.cid
$files = foreach ($id in $ids) { foreach ($s in 'train_ingested','val_ingested','val','test') { "data/processed/$s/$id.csv" } }
tar -czf eval_data.tgz $files
```

## Bước 1. Máy cá nhân: chạy 6 bảng prior LOCO (Anaconda Prompt, khoảng 2,5 giờ)

```
conda activate bayes
cd C:\Users\Admin\Downloads\MMM\research\prior_learning
python loco_prior_table.py --all-eval
```

Mỗi công ty in một dòng `xxxxxxxx: n ô, D17 đạt, 25.3 phút -> ...`. Dừng giữa chừng thì chạy lại lệnh, bảng đã có được bỏ qua.
Xong thì đẩy lên:

```
cd C:\Users\Admin\Downloads\MMM
git add reports/loco_priors
git commit -m "Bang prior LOCO cho 6 cong ty danh gia"
git pull --rebase
git push
```

## Bước 2. Codespaces: dự báo val với prior mặc định (chạy song song với bước 1)

Tải `eval_data.tgz` vào thư mục `/workspaces/MMM` (kéo thả vào Explorer), rồi:

```bash
export PYTHONNOUSERSITE=1
eval "$(conda shell.bash hook)"
conda activate bayes
cd /workspaces/MMM && git pull
tar -xzf eval_data.tgz
python scripts/forecast_eval.py --all --prior default --split val
```

## Bước 3. Codespaces: dự báo val với prior LOCO (sau khi bước 1 đã push)

```bash
git pull
python scripts/forecast_eval.py --all --prior loco --split val
python scripts/compare_forecast_eval.py --split val
git add reports/forecast_eval
git commit -m "Ket qua du bao val (mac dinh va LOCO)"
git pull --rebase && git push
```

Lần fit nào in `D17 KHÔNG đạt` thì chạy lại một lần, ví dụ:
`python scripts/forecast_eval.py 7b931b65f91d4ae452ad55dd221c1072 --prior loco --split val --redo --draws 2000`

## Bước 4. Kiểm tra kết quả val trước khi mở test

Trên máy cá nhân `git pull`, rồi đọc `reports/forecast_eval/summary_val.csv` và các `metrics.json`.
Không sửa script hay cấu hình sau bước này; nếu phải sửa thì sửa xong mới chạy lại cả val.

## Bước 5. Codespaces: dự báo test (một lần)

```bash
git pull
python scripts/forecast_eval.py --all --prior default --split test
python scripts/forecast_eval.py --all --prior loco --split test
python scripts/compare_forecast_eval.py --split test
git add reports/forecast_eval
git commit -m "Ket qua du bao test (mac dinh va LOCO)"
git pull --rebase && git push
```

Script từ chối chạy test của một công ty khi chưa có kết quả val của cả hai prior. Xong thì Stop Codespace.

## Cách đọc kết quả

- `reports/forecast_eval/summary_<split>.csv`: mỗi dòng một công ty, dòng cuối là trung bình các công ty đạt D17 cả hai lần.
  `crps_rel_*` là CRPS trung bình chia doanh thu thực trung bình (thấp hơn là tốt hơn); `crps_diff_pct` âm nghĩa là prior LOCO
  dự báo tốt hơn; `cov94_*`, `cov80_*` là độ phủ (gần 0,94 và 0,80 là tốt); `wape_*` là sai số trung vị theo tổng doanh thu;
  `n_learned_loco` là số kênh thật sự nhận prior học được (kênh không khớp dùng mặc định).
- `reports/forecast_eval/<cid>__<prior>__<split>/metrics.json`: `d17`, `priors` (prior từng kênh), `roi`, `metrics`, `git_commit`.
- `forecast.csv`: từng ngày dự báo với thực tế, trung vị, khoảng 80% (`q10`–`q90`), 94% (`q03`–`q97`) và CRPS ngày.
- `reports/loco_priors/<cid>.csv`: bảng prior cùng định dạng ứng dụng; `<cid>.json` có D17 và thời gian của lần fit giai đoạn 2.
