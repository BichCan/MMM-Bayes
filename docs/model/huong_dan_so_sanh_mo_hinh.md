# Hướng dẫn chạy so sánh mô hình hoàn thiện với các đối chứng (khóa luận mục 5.2)

Mô hình hoàn thiện (giai đoạn 2, cấu trúc đầy đủ, bản chính) được so với bốn đối chứng, cùng thước đo LOCO
(lpd, độ phủ và độ rộng khoảng 94% của ROI dự đoán cho công ty bị bỏ ra). Cơ sở: BDA3 mục 5.4–5.5, mô hình phân cấp
so với hai trường hợp riêng của nó là không gộp (τ = ∞) và gộp hết (τ = 0).

| Đối chứng | Có kết quả chưa | Cần fit | Chạy ở đâu |
|---|---|---|---|
| Tiên nghiệm mặc định của ứng dụng | Có (LOCO bản chính) | Không | — |
| Chỉ có tầng kênh (`structure_channel_only`) | Có (`reports/stage2_structure/structure_channel_only/`) | Không | — |
| Không gộp (tiên nghiệm ngầm giai đoạn 1) | Chưa | **Không**, tính lại từ kết quả có sẵn, vài phút | Máy cá nhân (Bước 1) |
| Gộp hết (`structure_pooled`) | Chưa | **Có**: 28 lần fit giai đoạn 2 | Codespaces (Bước 2–3) |

Mỗi nơi chỉ ghi vào thư mục riêng (máy cá nhân: `reports/final_comparison/`; Codespaces:
`reports/stage2_structure/structure_pooled/part1`, `part2`), nên `git pull` không xung đột.

## Bước 1. Máy cá nhân: đối chứng không gộp (chạy ngay, Anaconda Prompt)

```
conda activate bayes
cd C:\Users\Admin\Downloads\MMM
git pull origin prior-learning
cd research\prior_learning
python compare_final_model.py
```

In ra `[1/2]`, `[2/2]` rồi bảng so sánh. Dòng "Gộp hết" ghi "chưa chạy" là bình thường ở bước này.
Kết quả ở `reports/final_comparison/`. Không cần đợi Bước 2 mới gửi kết quả này.

## Bước 2. Máy cá nhân: đóng gói đầu vào cho Codespaces

`research/prior_learning/outputs/` không lên GitHub, nên phải mang mẫu ROI giai đoạn 1 và cache GMM sang.
Trong `research\prior_learning`:

```
tar -czf pl_inputs.tgz outputs/stage1/main_custom outputs/stage2/_lik_cache_main_custom.npz
```

## Bước 3. Codespaces: LOCO cấu trúc gộp hết (28 công ty)

**Trước khi chạy:** GitHub → Settings → Codespaces → *Default idle timeout* = 240 phút. Codespace tự tắt khi bạn không
thao tác quá thời gian này, kể cả khi lệnh đang chạy. Lệnh dưới dùng `nohup`, nên tắt tab trình duyệt vẫn chạy tiếp;
nếu codespace bị tắt, mở lại và chạy lại đúng lệnh đó: công ty đã xong được giữ, chỉ chạy phần còn lại.

Kéo thả `pl_inputs.tgz` vào `/workspaces/MMM/research/prior_learning` (Explorer bên trái), rồi trong Terminal:

```bash
export PYTHONNOUSERSITE=1
eval "$(conda shell.bash hook)"
conda activate bayes
cd /workspaces/MMM
git fetch origin prior-learning && git checkout prior-learning && git pull origin prior-learning
cd research/prior_learning
tar -xzf pl_inputs.tgz
nohup sh -c "python run_structure_loco.py --part 1 --variant structure_pooled && python run_structure_loco.py --part 2 --variant structure_pooled" > pooled.log 2>&1 &
tail -f pooled.log
```

`tail -f` chỉ để xem tiến độ, bấm Ctrl+C để thoát xem (lệnh vẫn chạy). Xem lại sau: `tail -n 20 pooled.log`.
Mỗi công ty in một dòng `(j/14) xxxxxxxx: n cặp, D17 đạt|KHÔNG đạt, t phút`. Cấu trúc gộp hết có ít tham số hơn bản
đầy đủ nên mỗi lần fit dự kiến nhanh hơn khoảng 25 phút của bản đầy đủ; xem số phút ở dòng đầu tiên để ước tổng thời gian
(14 công ty mỗi phần, hai phần chạy nối tiếp).

Không chạy hai phần song song: mỗi lần fit đã dùng cả 4 nhân (4 chain).

Lần fit trượt D17: theo cách đã làm với `structure_channel_only` (D61), **không chạy lại**; bảng so sánh chỉ dùng các
cặp mà cả hai cấu trúc đều đạt D17 và ghi số công ty đạt.

Xong cả hai phần (dòng cuối log: `Đã chép kết quả sang .../part2`), đẩy lên:

```bash
cd /workspaces/MMM
git add reports/stage2_structure/structure_pooled
git commit -m "LOCO cau truc gop het (structure_pooled), 28 cong ty"
git pull --rebase origin prior-learning
git push origin prior-learning
```

## Bước 4. Máy cá nhân: gộp hai phần và lập bảng cuối

```
cd C:\Users\Admin\Downloads\MMM
git pull origin prior-learning
cd research\prior_learning
python merge_structure_loco.py --variant structure_pooled
python compare_final_model.py
cd ..\..
git add reports/stage2_structure/structure_pooled reports/final_comparison
git commit -m "Bang so sanh mo hinh hoan thien voi 4 doi chung"
git push origin prior-learning
```

## Cách đọc `reports/final_comparison/comparison_table.csv`

- `lpd_diff_*` = lpd(mô hình hoàn thiện) − lpd(đối chứng), tính theo từng cặp công ty × kênh. **Dương: mô hình hoàn thiện
  dự đoán ROI của công ty mới tốt hơn.** lpd chỉ so được trong cùng một cặp, nên tổng hợp bằng trung bình, trung vị và
  `ty_le_cap_day_du_tot_hon`.
- `do_phu_*`: tỷ lệ cặp mà ROI ước lượng từ dữ liệu của công ty nằm trong khoảng 94% dự đoán. Gần 0,94 là hiệu chỉnh tốt.
- `do_rong_*`: độ rộng khoảng trên thang log ROI. Hẹp hơn mà vẫn phủ đủ thì tốt hơn.
- Đối chứng không gộp có lpd ≈ 0 theo cấu tạo (likelihood = hậu nghiệm / tiên nghiệm), nên `lpd_diff` của dòng này
  chính là lpd của mô hình hoàn thiện so với "không mượn thông tin".
