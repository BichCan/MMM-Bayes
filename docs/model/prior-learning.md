# Học prior ROI chung từ nhiều công ty (phương án hai giai đoạn)

Trạng thái (13/11/2026): giai đoạn 1 đã chạy xong cho 28/28 công ty, tất cả đạt D17. Giai đoạn 2 đã chốt thiết kế (D53–D55) và qua kiểm tra phục hồi giả lập; chưa chạy trên dữ liệu thật. Mọi lựa chọn của giai đoạn 2 phải chốt **trước khi xem kết quả** (mục 3). Mã quyết định Dxx tham chiếu Nhật ký quyết định.

## 1. Mục tiêu

Dùng dữ liệu của 28 công ty trong `data/processed/` để học **prior ROI theo ngành × kênh**. Prior này dùng làm mặc định ở Bước 3 cho dự án mới, thay cho hằng số `HIERARCHICAL_PRIOR` (ROI median 2.0, HDI 1.2–3.1) trong `src/services/features_frame.py`.

Việc train chạy **offline, tách hẳn khỏi backend** (xem mục 12). Backend là luồng xử lý cho người dùng và không bị sửa trong lúc train.

## 2. Dữ liệu

- 28 chuỗi là **28 công ty khác nhau**, không phải 28 vùng của một công ty. Tất cả đều có territory = "All Territories".
- **3 ngành:** Apparel (12 công ty), Home & Garden (9), Beauty & Fitness (7).
- **5 loại tiền:** GBP, USD, EUR, AUD, CLP. ROI không có đơn vị nên so sánh được giữa các công ty. Doanh thu thì **không được cộng dồn** giữa các công ty.
- **Khoảng thời gian lệch nhau:** mỗi công ty có từ 652 đến 1.440 ngày, rải từ 7/2019 đến 9/2023.
- **Chia theo thời gian:** train/val/test của từng chuỗi nằm trong `data/processed/{train,val,test}/`. Đầu ra ingestion nằm ở `train_ingested/` và `val_ingested/`.

## 3. Phân chia và quy tắc chốt trước

**Dùng cả 28 công ty, không giữ lại tập công ty riêng.**
- Đánh giá ngoài mẫu theo hai chiều:
  - **Theo công ty:** leave-one-company-out trên cả 28 công ty (mục 7.1).
  - **Theo thời gian:** tập test của từng chuỗi, tức 180 ngày cuối, chưa được dùng ở bất kỳ bước nào trước đó (mục 7.4).
- File prior dùng thật được học từ cả 28 công ty.

**Lý do không giữ lại một tập công ty.** Dữ liệu chỉ có 28 công ty trong 3 ngành. Cắt ra một tập giữ lại sẽ chỉ còn khoảng 5 công ty mỗi ngành, làm giai đoạn 2 yếu đi rõ rệt. Tập giữ lại chỉ cần thiết khi chọn mô hình theo kết quả đánh giá chéo, vì khi đó ước lượng hiệu năng bị lạc quan (Cawley & Talbot, 2010). Ở đây không chọn mô hình theo kết quả đánh giá chéo, nhờ quy tắc chốt trước dưới đây.

**Quy tắc chốt trước.**
- Trước khi chạy giai đoạn 2, chốt hết mọi lựa chọn:
  - ngưỡng loại
  - biến điều khiển
  - dạng Hill và cách scale chi tiêu (từ ablation trên 6 chuỗi, D45)
  - prior của giai đoạn 1 và giai đoạn 2
  - phương án chính và các phương án độ nhạy
- **Bằng chứng:** commit `docs/model/prior-learning.md` và `research/prior_learning/config.yaml` lên git **trước khi** chạy giai đoạn 2. Mã commit kèm thời gian là bằng chứng cấu hình đã có trước khi xem kết quả.
- Sau khi xem kết quả leave-one-company-out, **không sửa phương án chính**. Mọi thay đổi chỉ được ghi thành phân tích độ nhạy (mục 8), mỗi thay đổi một commit riêng.

## 4. Giai đoạn 1: đo ROI của từng công ty

Fit **riêng từng công ty, chỉ trên tập train**, bằng **mô hình tự dựng của baseline (H0)**, không dùng PyMC-Marketing (D41 sửa đổi, D49). Fit riêng giúp tránh việc điền 0 vào lưới ngày chung (mục 10).

**Vì sao không dùng PyMC-Marketing.** Ban đầu kế hoạch dùng PyMC-Marketing 1.4.0. Khi chạy cầu nối trên công ty cbfad6a9, sau khi sửa prior nền (D47) thì ROI các kênh Google khớp baseline, nhưng meta_facebook lệch (2,76 so với 1,70). Fit lại baseline với σ không đổi cho meta_facebook 2,74, nên chênh lệch đến từ cách đặt σ. Thử σ không đổi trên 6 chuỗi ablation (D49): CRPS gần như bằng (0,2875 so với 0,2866) nhưng độ phủ 80% tụt từ 0,82 xuống 0,74 và có 7 divergence. Thư viện không hỗ trợ σ tỷ lệ theo mức nền, nên giai đoạn 1 dùng mô hình tự dựng.

### Cấu hình mô hình

Code lấy nguyên văn từ notebook baseline (`research/prior_learning/ablation/baseline_sigma_test.ipynb`), chạy qua `stage1_fit_custom.py` trong env conda `bayes` (PyMC 5.25.1).

| Thành phần | Lựa chọn | Ghi chú |
|---|---|---|
| Biến mục tiêu | Doanh thu thuần = `all_purchases_original_price − all_purchases_gross_discount` | D01. Chia cho trung vị các giá trị dương |
| Kênh | Mọi cột `*_spend` có chi ở ít nhất 1 ngày train | Phương án A. Bỏ kênh có chi < 0,1% tổng chi train **trước khi fit** (D50: không có thông tin, gây divergence); 23 cặp bị bỏ, ghi trong `summary.json` |
| Scale chi tiêu | Chia max của train từng kênh | D45: p95 không tốt hơn max |
| Adstock | Hình học, L_MAX = 28, λ ~ Beta(2, 2) | |
| Saturation | Hill, K ~ Beta(2, 2), s ~ Gamma(3, 2) tự do, β ~ HalfNormal(0,5) | D45: cố định s = 1 làm CRPS tệ hơn 10% và tỷ lệ β gần 0 tăng gấp 3 |
| Mùa vụ | Fourier năm bậc 3, tuần bậc 2 | |
| Trend | Tuyến tính từng khúc, nút cách 120 ngày, trọng số N(0; 0,3), **neo nút đầu bằng 0** | D51: hàng cơ sở nội suy cộng lại bằng 1 nên intercept trùng với trend; neo nút đầu đưa R-hat từ 1,0144 về 1,004 |
| Sự kiện | Black Friday; Thanksgiving → Cyber Monday | Như baseline |
| Likelihood | Student-t, ν = 1 + Gamma(2; 0,1), σ_t = σ_rel · max(mức nền_t; 0,05) | D23, D25, D49 |
| Prior | Cố định, như baseline | Không bao giờ lấy từ kết quả giai đoạn 2 |
| Sampler | 4 chain × 1.000 tune + 1.000 mẫu, target_accept 0,99, max_treedepth 10, seed 42 | target_accept 0,9 và 0,95 còn divergence ở pilot; 0,99 cho 0 divergence [45]–[47] trong Nhật ký |

### Kết quả ablation Hill (D45, đã chốt)

Quy tắc chọn ghi vào Nhật ký trước khi mở kết quả: (1) lọc theo D17; (2) bỏ phương án tham số Hill không nhận diện được; (3) giữ phương án có CRPS không kém H0 (D37); (4) hòa thì chọn phương án đơn giản hơn. Trên 6 chuỗi (phân tầng theo ngành, seed 2026, gốc val), H0 (s tự do, scale max) có CRPS 0,287, độ phủ 80% là 0,82, tỷ lệ β gần 0 là 0,11. Chốt H0.

### Đầu ra cho mỗi công ty × kênh

`outputs/stage1/main_custom/<company_id>/`:
- `roi_draws.csv`: mẫu posterior ROI (4.000 mẫu; c6a5d39d có 8.000 vì chạy lại) và 1.000 mẫu prior predictive cũ.
- `roi_prior_draws.csv`: **10.000 mẫu prior predictive ROI** (D52, `resample_prior.py`, seed 52). Đây là mẫu dùng cho mẫu số ở giai đoạn 2.
- ROI = tổng đóng góp của kênh trên kỳ train / tổng chi của kênh trên kỳ train, tính bằng cùng một hàm (`roi_from_trace.roi_draws`) cho prior và posterior, với **chi tiêu thật của chính công ty đó**.
- `summary.json`: kênh, kênh bị bỏ, ROI tóm tắt, tỷ trọng chi, chẩn đoán D17, thống kê NUTS, kiểm tra prior predictive.
- `diagnostics.csv`: R-hat (tự tính, rank-normalized split, không làm tròn), ESS bulk và tail cho từng tham số.

**Kết quả giai đoạn 1 (12/11/2026):** 28/28 công ty đạt D17 (c6a5d39d phải chạy lại với 2.000 mẫu mỗi chain, `rerun_d17_fail.py`), 0 divergence trên cả 28, kiểm tra prior predictive cho 79–96% mức doanh thu trung bình nằm trong [0,2; 5] lần trung vị thật. Thời gian fit 7–64 phút mỗi công ty, tổng khoảng 11 giờ. Có 142 cặp công ty × kênh.

Prior ngầm của log ROI không chuẩn. Prior HalfNormal của β dồn nhiều khối lượng về gần 0, nên log ROI có đuôi trái rất dài. Vì vậy phải giữ **mẫu**, không chỉ giữ trung bình ± độ lệch chuẩn.

## 5. Giai đoạn 2: meta-analysis trên log ROI

### 5.1. Loại prior của giai đoạn 1 ra khỏi dữ liệu

Posterior của giai đoạn 1 = prior × likelihood. Giai đoạn 2 chỉ được dùng **likelihood**. Nếu không loại prior ra, những cặp có ít thông tin sẽ kéo μ về tâm của prior mặc định.

**Cách chính (theo mẫu, dựa trên Lunn và cộng sự 2013, mục 3.2.2):** Lunn dùng mẫu posterior giai đoạn 1 làm đề xuất Metropolis–Hastings ở giai đoạn 2, và tỷ số chấp nhận là p(θ | μ, Σ) / p(θ), tức prior giai đoạn 1 nằm ở mẫu số. Bài khuyên khoảng 10.000 mẫu mỗi tham số; vì vậy mẫu prior được lấy lại 10.000 mẫu (D52). Dự án dùng NUTS nên cần mật độ liên tục, do đó ước lượng mật độ từ mẫu như sau:
- Với mỗi công ty × kênh, khớp một mật độ linh hoạt, ví dụ hỗn hợp vài phân phối chuẩn, cho mẫu posterior và cho mẫu prior predictive của log ROI.
- Likelihood xấp xỉ: `L_kc(θ) ∝ p_post(θ) / p_prior(θ)`. Đưa vào giai đoạn 2 bằng `pm.Potential`.
- **Chặn đuôi:** phần gây nổ là **mẫu số**. Ở đuôi, mật độ prior ước từ mẫu rất nhỏ, nên tỷ số dao động mạnh.
  - Chỉ kẹp **log p_prior**: ngoài khoảng phân vị 0,5%–99,5% của mẫu posterior, log p_prior giữ bằng giá trị ở biên.
  - **log p_post** (hỗn hợp chuẩn) vẫn tính bình thường. Nó giảm mượt khi ra xa, nên log tỷ số vẫn liên tục, NUTS không gặp bước nhảy, và các giá trị θ xa vùng posterior vẫn bị phạt.
  - Không kẹp cả log tỷ số. Làm vậy likelihood sẽ phẳng ra ngoài vùng có dữ liệu, có thể đẩy σ_c lên và làm prior cho công ty mới rộng ra.
  - Phương án thay thế: ngoại suy tuyến tính log tỷ số từ biên. Cách này phải chọn thêm độ dốc nên không dùng làm phương án chính.
- `L_kc` chỉ xác định đến một hằng số nhân. Vì vậy các so sánh dựa trên nó (mục 7.1) chỉ có nghĩa khi so hai prior trên **cùng** một cặp k × c.

**Cách đối chiếu (công thức chuẩn).** Nếu prior ≈ N(m₀, s₀²) và posterior ≈ N(y, s²):

```
1/ŝ² = 1/s² − 1/s₀²
ŷ    = ŝ² · (y/s² − m₀/s₀²)
```

Chỉ dùng để kiểm tra chéo với cách chính.

**Quy tắc loại cặp (D44 và D48, đã chốt 12/11/2026).**
- **Không loại cặp theo độ co hẹp của posterior so với prior (D44, phương án b).** Cặp không có thông tin có posterior ≈ prior, nên `L_kc(θ)` gần hằng số theo θ và tự không ảnh hưởng tới μ, σ ở giai đoạn 2. Không cần loại bằng tay.
- **Lý do bỏ quy tắc cũ.** Quy tắc cũ đo tỷ số độ rộng HDI 94% của log ROI posterior / prior và loại cặp có tỷ số > 0,9. Trên 142 cặp, nó loại 31 cặp, và cả 31 đều **có thông tin** nếu đo trên thang ROI (tỷ số 0,04–0,70): posterior dồn về ROI thấp, ví dụ 1006734b meta_facebook trung vị 0,41 so với prior 6,8. Trên thang log, phần gần ROI = 0 kéo dài HDI. Đo độ co hẹp chỉ bắt được kiểu học "thu hẹp" mà bỏ qua kiểu học "dịch chuyển", nên quy tắc cũ loại có hệ thống các cặp ROI thấp và làm prior học được chệch lên.
- **Phương án đã so:** (a) đo co hẹp trên thang ROI (ngưỡng 0,9 loại 9 cặp) — giữ làm phân tích độ nhạy (mục 8); (c) độ chồng lấp hoặc KL giữa posterior và prior — chỉ dùng để mô tả mức thông tin của từng cặp, không dùng để loại vì không có ngưỡng có cơ sở.
- **Loại cặp chi < 1% tổng chi train của công ty (D48).** Với chi nhỏ, một phần doanh thu nhỏ gán nhầm cũng thành ROI rất lớn, và posterior vẫn hẹp. Bằng chứng: trung vị ROI theo tỷ trọng chi là 11,6 (0,1–0,5%), 2,9, 2,2, 4,0, 3,7, 2,0 (≥ 10%); ví dụ d8b130f0 google_display ROI 215 ở 0,74% chi, 2503bb38 google_search ROI 129 ở 1,1% chi. Ngưỡng 1% loại 29 cặp. Độ nhạy: 0,5% và 2%.
- Ghi lại các cặp bị loại và báo cáo tỷ lệ bị loại theo kênh. Prior của kênh hay bị loại chỉ đại diện cho các công ty chi đủ lớn cho kênh đó.

### 5.2. Mô hình: phân loại chéo (D53, D54, D55; đã chốt 13/11/2026)

Thay cho thiết kế cũ (ngành là hiệu ứng cố định, mỗi kênh một mô hình riêng, ô dưới 3 công ty dùng mức chung của kênh). Doanh nghiệp lồng trong ngành; kênh cắt chéo với cả ngành và doanh nghiệp (mô hình phân loại chéo, Browne, Goldstein & Rasbash 2001). Đơn vị là cặp doanh nghiệp × kênh:

```
θ_kc = μ0 + α[ngành(k)] + γ[c] + δ[ngành(k), c] + u[k] + b · x_kc + σ · e_kc     # log ROI thật của cặp k × c
α ~ N(0, τ_ngành²), γ ~ N(0, τ_kênh²), δ ~ N(0, τ_ô²), u ~ N(0, τ_công ty²), e ~ N(0, 1)
x_kc = log(tỷ trọng chi của kênh c trong công ty k) − trung bình của tập đang fit
dữ liệu: pm.Potential(Σ log L_kc(θ_kc))    # likelihood đã loại prior (mục 5.1)
```

- **Vì sao đặt trước, không chọn theo dữ liệu.** Cấu trúc lấy từ cách dữ liệu được nhóm và giả định có thể hoán đổi ở từng tầng (BDA3 mục 1.2, 5.2). Tỷ trọng chi là biến giải thích đưa vào để phần còn lại có thể hoán đổi. Hiệu quả của cấu trúc được đánh giá sau, bằng so sánh ở mục 7.2 (D55).
- **Co tự động.** Mỗi nhóm hệ số có τ riêng học từ dữ liệu; nhóm ít tác dụng có τ gần 0 nên tự co về 0 (Gelman 2005, mục 3). Trong mỗi nhóm, cặp đo chắc có trọng số lớn hơn; trọng số của mức chung là 1/(ŝ² + τ²), có trần 1/τ² (BDA3 phương trình 5.17, 5.20).
- **Dùng tỷ trọng chi, không dùng mức chi:** 5 loại tiền không so được với nhau.
- **Tham số hóa không tâm** cho mọi nhóm (Betancourt & Girolami 2013).

**Prior (đặt từ lập luận về thang đo, không nhìn kết quả giai đoạn 1):**

| Tham số | Prior | Lý do | Biến thể độ nhạy |
|---|---|---|---|
| μ0 | N(0; 1,5²) | Tâm ROI = 1 (hòa vốn), trung lập; không đặt ở log 2 vì prior mặc định ROI 2,0 là đối thủ so sánh. 95% ứng với ROI 0,05–19 | N(0; 3²) |
| τ_ngành | HalfNormal(0,5) | Chỉ 3 ngành nên chặt hơn; Röver và cộng sự 2021 dùng half-normal cho độ phân tán khi có rất ít nghiên cứu. Thuộc họ half-t mà Gelman 2006 khuyên khi số nhóm < 5, nhưng là biên có nhiều thông tin hơn | Half-Cauchy(0; 0,5) (Gelman 2006; BDA3 mục 5.7), **bắt buộc báo cáo** |
| τ_kênh | HalfNormal(1) | 7 kênh; ROI giữa các kênh có thể chênh nhiều | |
| τ_ô, τ_công ty | HalfNormal(0,5) | Phần lệch thêm ngoài hiệu ứng chính, kỳ vọng nhỏ hơn | |
| b | N(0; 0,5²) | Tỷ trọng chi gấp khoảng 2,7 lần thì ROI đổi tối đa khoảng e^±1 với xác suất 95%; không ép dấu âm | Bỏ biến (b = 0) |
| σ | HalfNormal(1) | Röver và cộng sự 2021: chọn thang theo mức phân tán hợp lý; ROI giữa doanh nghiệp phân tán hơn hiệu ứng thuốc giữa các thử nghiệm nên dùng 1 thay vì 0,5 | HalfNormal(0,5); Half-Cauchy(1) |

Các thang 0,5 và 1 là lập luận về thang đo, không có nguồn MMM; được kiểm tra bằng phục hồi giả lập (mục 7.3) và độ nhạy (mục 8).

**Sampler:** 4 chain × 1.000 tune + 2.000 mẫu, target_accept 0,99, seed 2026. Với 0,95 và 1.000 mẫu, phục hồi giả lập trượt D17 ở 6/20 lần (R-hat 1,012–1,017 hoặc 1–2 divergence); với cấu hình mới đạt 3/3 trên kịch bản trượt nhiều nhất. Tăng target_accept làm bước nhảy nhỏ hơn, chậm hơn nhưng không đổi phân phối đích (Hoffman & Gelman 2014; Betancourt 2017 mục 6.2).

### 5.3. Prior cho công ty mới thuộc ngành v, kênh c

Prior là **phân phối của một công ty mới**, không phải mức trung bình của ngành. Với mỗi mẫu posterior s:

```
log ROI_mới = μ0ˢ + αˢ_v + γˢ_c + δˢ_v,c + bˢ · x_ref + τ_công tyˢ · z₁ + σˢ · z₂,   z₁, z₂ ~ N(0, 1)
```

- x_ref = trung vị tỷ trọng chi của kênh c trong dữ liệu (đã trừ tâm). Ô ngành × kênh không có công ty nào vẫn có prior (δ lấy từ N(0; τ_ô²)) nhưng rộng hơn; không cần ngưỡng số công ty.
- Lấy median và HDI 94% của exp(log ROI_mới), ghi theo định dạng `{median, hdi_low, hdi_high}` mà Bước 3 đang dùng, kèm số công ty của ô và của kênh.
- Backend hiện chỉ nhận một prior cho mỗi ngành × kênh nên prior xuất tại x_ref; muốn dùng đúng theo tỷ trọng chi của dự án thì phải sửa Bước 3 (quyết riêng ở bước 7).

**Phạm vi áp dụng.** Prior chỉ đúng cho dự án dùng **cùng định nghĩa doanh thu**: doanh thu thuần = giá gốc − giảm giá. Dự án dùng doanh thu gộp, số đơn hàng hay biến mục tiêu khác thì ROI mang nghĩa khác, nên không được dùng prior này. File prior phải ghi rõ định nghĩa doanh thu ngay trong nội dung. Cờ sự kiện của giai đoạn 1 (Black Friday; thứ Năm Thanksgiving → Cyber Monday) khác mặc định của app (Black Friday; thứ Bảy → thứ Hai); nên thống nhất khi nối vào app.

## 6. Chống data leakage

Kết quả giai đoạn 1 là **dữ liệu quan sát** của giai đoạn 2, không phải prior của nó. Vì vậy thiết kế hai giai đoạn không gây leakage nếu giữ các quy tắc sau.

| # | Rủi ro | Quy tắc |
|---|---|---|
| 1 | Giai đoạn 1 nhìn thấy val/test | Giai đoạn 1 chỉ fit trên **train** |
| 2 | Dùng prior cho chính công ty đã góp vào nó | Khi đánh giá, prior cho công ty k lấy từ giai đoạn 2 **không có k** |
| 3 | Vòng lặp giữa hai giai đoạn | Giai đoạn 1 luôn dùng prior mặc định cố định |
| 4 | Prior của giai đoạn 1 lọt vào giai đoạn 2 | Loại prior ra theo mục 5.1 |
| 5 | Chọn thiết kế theo kết quả đánh giá chéo | Chốt mọi lựa chọn và commit trước khi chạy giai đoạn 2 (mục 3). Sau đó không sửa phương án chính |
| 6 | Chọn phương án sau khi xem kết quả | Phương án chính và ngưỡng chốt trước. Các phương án khác chỉ là phân tích độ nhạy (mục 8) |

## 7. Đánh giá

### 7.1. Tiêu chí chính: độ hiệu chỉnh của prior (leave-one-company-out)

Với mỗi công ty k trong 28 công ty, và mỗi kênh c không bị loại:
1. Chạy giai đoạn 2 trên 27 công ty còn lại.
2. **Log predictive density (theo cách chính ở mục 5.1).** Rút θ của một công ty mới (mục 5.3, với ngành, kênh và tỷ trọng chi thật của cặp) trên các mẫu posterior của giai đoạn 2, rồi tính `log( trung bình của L_kc(θ) )`.
   - Đây là quy tắc chấm điểm "chuẩn" (proper scoring rule): trừ điểm cả khi prior quá rộng lẫn khi quá hẹp.
   - Vì `L_kc` chỉ xác định đến một hằng số, con số này chỉ dùng để so hai prior trên cùng một cặp, không so giữa các cặp.
3. **Độ phủ và độ rộng (xấp xỉ chuẩn).** Dùng `ŷ, ŝ` từ công thức chuẩn ở mục 5.1, kiểm tra `ŷ_kc` có nằm trong HDI 94% của `N(trung bình θ, phương sai θ + ŝ_kc²)` không, và ghi độ rộng HDI.
   - Phải cộng ŝ² vì `ŷ_kc` là một số đo có sai số. Nếu so `ŷ_kc` với HDI của prior ROI, độ phủ sẽ thấp giả tạo.
   - Đây là xấp xỉ, vì likelihood thật không chuẩn. Log predictive density ở bước 2 mới là thước đo chính.

**So sánh:** prior học được so với prior mặc định ROI 2.0, viết thành phân phối cụ thể:

```
log ROI ~ N(log 2, s_d²),   s_d = (log 3,1 − log 1,2) / (2 × 1,881)
```

1,881 là giá trị z ứng với HDI 94% của phân phối chuẩn. Đây cũng là cách backend đang quy đổi trong `lognormal_from`, với `HDI_Z = 1.881`.
- Log predictive density của prior mặc định: thay θ ~ N(log 2, s_d²) vào bước 2.
- Phân phối dự đoán dùng cho độ phủ: `N(log 2, s_d² + ŝ²)`.
- Prior tốt có độ phủ gần 94%, hẹp hơn, và log predictive density cao hơn.
- Báo cáo **theo kênh**. Các cặp của cùng một công ty không độc lập với nhau, nên không gộp tất cả cặp lại rồi coi như các lần thử độc lập.

Đây là kiểm tra ngoài mẫu không cần biết ROI thật.

Cài trong `stage2_meta.py --mode loco` (đầu ra `loco_pairs.csv`, `loco_by_channel.csv`, `loco_d17.csv`). Mỗi lần fit cũng phải đạt D17.

### 7.2. So sánh cấu trúc (D55, đã chốt 13/11/2026)

Cách làm theo BDA3 mục 5.4–5.5: cấu trúc đặt trước, rồi so với các cấu trúc đơn giản hơn (gộp hết và không gộp là hai trường hợp riêng của mô hình phân cấp, τ = 0 và τ = ∞). Chạy LOCO giống mục 7.1 cho:

| Biến thể | Cấu trúc | Kiểm tra |
|---|---|---|
| `structure_pooled` | μ0 + b·x + σ | Có cần phân biệt ngành, kênh không |
| `structure_channel_only` | + γ_kênh | Ngành có giúp ích không |
| `structure_additive` | + α_ngành + γ_kênh | Tương tác ngành × kênh có cần không |
| `structure_no_company` | Bỏ u | Hiệu ứng công ty có thật không |
| Phương án chính | Đủ các tầng | |

Mọi cấu trúc giữ biến tỷ trọng chi để chỉ so phần phân cấp. **Quy tắc viết trước:** giữ cấu trúc đầy đủ làm phương án chính; nếu cấu trúc đơn giản hơn tốt hơn thì báo cáo nguyên trạng, không đổi phương án chính (mục 3). Kèm bảng **thành phần phương sai** từ `--mode full` (`variance_components.csv`): τ và độ lệch chuẩn thực tế của hệ số từng tầng, khoảng 90% (Gelman 2005 mục 3.5).

### 7.3. Kiểm tra phục hồi trên dữ liệu giả lập

`synth_recovery.py`: dùng cấu trúc thật (ngành, kênh, công ty, tỷ trọng chi của 113 cặp) và mẫu prior thật, giá trị thật đặt trước, số đo y ~ N(θ; s²) với s ~ U(0,15; 1,2); chạy nguyên quy trình giai đoạn 2. Hai kịch bản: `base` (τ_ngành = 0,3) và `no_industry` (τ_ngành = 0). Kết quả 13/11/2026 (10 lần mỗi kịch bản, sampler cũ): tỷ lệ phủ 90% của các tham số 0,8–1,0, θ phủ 0,89 / 0,88, độ chệch nhỏ; τ_ngành gần như không học được từ 3 ngành (khi thật = 0, trung vị 0,24, phân vị 95% tới 0,88); τ_công ty có xu hướng thấp hơn thực tế ở một số lần. Sampler mới: 3/3 đạt D17. Chi tiết trong Nhật ký.

### 7.4. Tiêu chí phụ
- Fit lại từng công ty với prior leave-one-company-out của nó (học từ 27 công ty kia), rồi đo dự báo trên **tập test theo thời gian** (180 ngày cuối).
- So sánh với fit dùng prior mặc định ROI 2.0.
- CRPS trước đây hầu như không đổi giữa các phương án, nên chỉ số này khó phân biệt prior tốt với prior xấu. Vì vậy nó chỉ là tiêu chí phụ.
- Tập test này kiểm tra **dự báo** của từng công ty, không kiểm tra **độ hiệu chỉnh của prior** giữa các công ty. Độ hiệu chỉnh do mục 7.1 đảm nhận.

## 8. Phân tích độ nhạy

Mỗi dòng chỉ thay một thành phần so với phương án chính. Kết quả dùng để báo cáo mức độ vững của kết luận, không dùng để chọn lại phương án chính.

| Thành phần | Phương án chính | Phương án độ nhạy |
|---|---|---|
| Loại theo độ co hẹp (D44) | Không loại | Loại cặp có tỷ số độ rộng HDI 94% của **ROI** posterior / prior > 1 − c, với c = 0,05; 0,10; 0,20 |
| Ngưỡng tỷ trọng chi (D48) | 1% | 0,5% và 2% |
| Cờ sự kiện giai đoạn 1 | Black Friday; thứ Năm Thanksgiving → Cyber Monday (tính từ ngày, mọi công ty) | Một lượt fit lại 28 công ty (tag `main_custom_events`): thêm cột `christmas_window` của dữ liệu (1/12–26/12) cho mọi công ty, và Memorial Day, Labor Day, July 4 **chỉ cho công ty dùng USD** |
| Giai đoạn 2 (`config.yaml` stage2.sensitivity) | Như mục 5.2 | Bỏ biến tỷ trọng chi; ngành là hiệu ứng cố định; τ_ngành ~ Half-Cauchy(0; 0,5); nhiễu Student-t (ν = 4); σ ~ HalfNormal(0,5) và Half-Cauchy(1); μ0 ~ N(0; 3²) |
| Scale chi tiêu | Max | p95 (đã so ở ablation D45, không tốt hơn) |

Ngoài các dòng trên, báo cáo thêm KL(posterior ‖ prior) của từng cặp để mô tả mức thông tin, và có thể dùng phương pháp power-scaling (Kallioinen và cộng sự 2023) để đo độ nhạy theo prior và likelihood.

## 9. So sánh với baseline

Giai đoạn 1 dùng **chính mô hình baseline H0**, chỉ khác ba điểm: neo nút trend đầu (D51), target_accept 0,99 thay vì 0,9, và bỏ kênh chi < 0,1% trước khi fit (D50). Phương án A giữ mọi kênh có chi, thay cho quy tắc baseline (≥ 50% số ngày có chi, tối đa 3 kênh).

Bảng dưới ghi lại khác biệt với PyMC-Marketing đã kiểm tra trước khi bỏ thư viện (mục 4):

| Thành phần | Baseline / mô hình giai đoạn 1 | PyMC-Marketing 1.4.0 |
|---|---|---|
| Likelihood | Student-t, ν = 1 + Gamma(2; 0,1), σ tỷ lệ theo mức nền | Student-t, σ **không** tỷ lệ theo mức nền: ngày doanh thu cao như Black Friday nặng hơn. Đây là nguyên nhân lệch ROI meta_facebook (D49) |
| Prior nền | Đặt trên y đã chia trung vị | Mặc định quá rộng (8% prior predictive hợp lý); phải co theo r = trung vị / max (D47) |
| Trend | Từng khúc, nút cách 120 ngày | `LinearTrend` có changepoint |
| Saturation | Hill, tham số K, s | `HillSaturation`, tham số kappa, slope, beta |
| Prior ROI | Ngầm định qua β và saturation, lấy bằng prior predictive | Như cột bên |

## 10. Lưu ý kỹ thuật về PyMC-Marketing 1.4.0

Giữ lại làm hồ sơ (thư viện không còn dùng cho giai đoạn 1). Các điểm dưới đây đã kiểm tra trên mã nguồn bản 1.4.0.

- **Phiên bản:** yêu cầu Python ≥ 3.12 và `pymc>=6.4.0,<6.5.0`. Cài trong môi trường train riêng và ghim `pymc-marketing==1.4.0`. **Không** thêm vào `pyproject.toml` của backend.
- **Lớp `MMM`** nằm ở `pymc_marketing.mmm`. Đường dẫn cũ `pymc_marketing.mmm.multidimensional` đã bị đánh dấu không dùng nữa.
- **Panel thưa bị điền 0.** Lớp `MMM` gọi `.fillna(0)` trên lưới ngày × chuỗi. Fit chung 28 công ty lệch ngày nhau sẽ tạo khoảng 35% ô doanh thu và chi tiêu bằng 0 giả. Đây là lý do giai đoạn 1 fit riêng từng công ty.
- **Lớp `MMM` gộp beta, không gộp ROI.** Beta tính trên dữ liệu đã scale riêng từng công ty, nên phần phân cấp đặt ở giai đoạn 2, trên log ROI.
- **Scale mặc định:** `DataDerivedScaling(method="max")` cho cả doanh thu và chi tiêu. Có thể đổi qua tham số `scaling`.
- **Thành phần dùng tới:** `GeometricAdstock`, `HillSaturation`, `LinearTrend`/`LinearTrendEffect`, `FourierEffect` + `WeeklyFourier`, `HSGPKwargs`.

## 11. Giới hạn và mục còn chờ

**Giới hạn**
- Kênh mà ít công ty chi tiền, ví dụ TikTok, sẽ có prior dựa vào mức chung và rộng hơn. Như vậy là đúng: ít bằng chứng thì prior kém chắc chắn.
- Giai đoạn 1 không mượn thông tin giữa các công ty, nên công ty ít dữ liệu có ROI rất bất định. Giai đoạn 2 bù lại một phần qua likelihood của từng cặp.
- Prior chỉ đại diện cho các công ty và kênh còn lại sau khi loại (mục 5.1).
- ROI là ROI trung bình của kỳ train. Khi tối ưu ngân sách, dùng ROI cận biên lấy từ response curve.
- Ngưỡng 1% của D48 có bằng chứng thực nghiệm (mục 5.1) nhưng không có nguồn lý thuyết; có phân tích độ nhạy 0,5% và 2%. (Ngưỡng 3 công ty của thiết kế cũ đã bỏ theo D54.)
- Mật độ prior và posterior của log ROI ước lượng từ mẫu (10.000 mẫu prior, 4.000 mẫu posterior mỗi cặp). Số mẫu posterior ít hơn mức Lunn và cộng sự khuyên; tăng thêm phải fit lại khoảng 11 giờ, chỉ làm nếu kiểm tra giai đoạn 2 cho thấy cần.
- Không làm phân tích độ nhạy theo cách mô hình trend (ví dụ intercept thay đổi theo thời gian bằng HSGP): phải thêm thành phần mới vào mô hình và fit lại khoảng 11 giờ (quyết 12/11/2026). ROI có thể nhạy với cách mô hình trend; chưa kiểm tra.
- ROI cao của kênh tìm kiếm có thể do quảng cáo đón nhu cầu có sẵn, ví dụ 36558b27 google_search (13% chi) ROI 44,8. Đây là nhiễu lẫn mô hình không tách được, cần nêu khi diễn giải.
- Chưa tìm thấy dự án MMM nào học prior ROI theo đúng cách chia posterior cho prior rồi gộp theo ngành; cơ sở phương pháp đến từ meta-analysis hai giai đoạn (Lunn và cộng sự 2013; Hooten và cộng sự 2021).
- **Chỉ 3 ngành nên dữ liệu gần như không xác định được τ_ngành** (phục hồi giả lập, mục 7.3): mức khác biệt giữa ngành chủ yếu do prior quyết định. Vì vậy biến thể Half-Cauchy và so sánh cấu trúc (mục 7.2) là bắt buộc báo cáo.
- **Kênh rất ít công ty:** sau D48, google_display chỉ có 2 công ty trên cả 28, google_video 4. Prior của các kênh này chủ yếu đến từ mức chung và rất rộng.
- τ_công ty có xu hướng ước lượng thấp ở một số lần phục hồi giả lập (có thể do τ_công ty và σ cùng giải thích phân tán cấp cặp, mỗi công ty chỉ khoảng 4 cặp).
- Sai số xấp xỉ mật độ (hỗn hợp chuẩn): log L sai ≤ 0,1 với cặp nhiều thông tin, tới 0,46 với cặp ít thông tin.
- Giai đoạn 1 không có cờ Giáng sinh ở phương án chính (chỉ Fourier năm bậc 3); kiểm tra bằng lượt độ nhạy cờ sự kiện (mục 8).
- Lunn và cộng sự dùng Metropolis–Hastings trên chính mẫu giai đoạn 1; dự án ước lượng mật độ rồi dùng NUTS, nên có thêm sai số xấp xỉ. Việc không gộp nền, trend, adstock giữa các công ty là lựa chọn thiết kế (chỉ phân cấp ROI), không phải cái giá của hai giai đoạn.
- Không có tập công ty giữ lại. Tính trung thực của kết quả đánh giá dựa vào quy tắc chốt trước (mục 3).

**Mục còn chờ (phải xong trước bước 5 ở mục 12)**
- Commit chốt trước (mục 3).

## 12. Các bước thực hiện

**Nguyên tắc: tách hẳn khỏi backend.** `src/`, `pyproject.toml` và `uv.lock` không bị sửa trong các bước 1–6. Việc train nằm trong một thư mục riêng, có môi trường Python riêng:

```
research/prior_learning/
  pyproject.toml          # môi trường uv riêng (pymc-marketing==1.4.0), dùng cho data_io và bản PyMC-Marketing cũ
  config.yaml             # mọi lựa chọn ở mục 4, 5, 8, không hard-code
  data_io.py, diagnostics.py
  stage1_fit_custom.py    # giai đoạn 1, mô hình tự dựng (chạy trong env conda bayes)
  stage1_fit.py           # bản PyMC-Marketing, giữ làm hồ sơ
  run_stage1_all.py       # chạy cả lô giai đoạn 1
  rerun_d17_fail.py       # chạy lại công ty không đạt D17 với gấp đôi mẫu
  resample_prior.py       # D52: lấy lại 10.000 mẫu prior, không fit lại
  ablation/               # notebook và script ablation D45, D49
  stage2_lik.py           # likelihood posterior/prior của từng cặp (mục 5.1)
  stage2_meta.py          # giai đoạn 2: --mode full | loco, --variant <biến thể>; tự từ chối chạy nếu chưa commit chốt trước
  synth_recovery.py       # kiểm tra phục hồi trên dữ liệu giả lập (mục 7.3)
  outputs/                # kết quả (không commit)
```

**Tiến độ (13/11/2026):** bước 1–4 xong; giai đoạn 2 đã viết và qua kiểm tra phục hồi giả lập; còn commit chốt trước rồi chạy bước 5.

Các script chỉ **đọc** `data/processed/*_ingested/` và ghi vào `outputs/`. Mỗi bước có tiêu chí "xong khi"; chỉ sang bước sau khi bước trước đạt.

**Bước 1. Dựng môi trường train riêng**
- Tạo `research/prior_learning/` với `pyproject.toml` riêng, rồi chạy `uv sync` trong thư mục đó.
- Thêm `research/prior_learning/outputs/` và `.venv` vào `.gitignore`.
- Xong khi: `import pymc_marketing` chạy được trong môi trường này, và `pyproject.toml`, `uv.lock` của backend không đổi.
- Sau D49, giai đoạn 1 chạy trong env conda `bayes` (PyMC 5.25.1, có g++ cho PyTensor), cùng môi trường với ablation.

**Bước 2. Chốt đầu vào và cấu hình**
- Giải quyết các mục còn chờ ở mục 11.
- Viết `config.yaml` theo mục 4, 5 và 8.
- **Commit chốt trước:** commit `config.yaml` và `docs/model/prior-learning.md` trước khi chạy giai đoạn 2 (mục 3). Commit này có thể làm ngay ở bước 2, hoặc muộn nhất ngay trước bước 5.
- Viết hàm nạp dữ liệu train của một công ty, kèm kiểm tra ngày bị thiếu bên trong chuỗi.
- Xong khi: cấu hình đã chốt và hàm nạp dữ liệu có test.

**Bước 3. Chạy thử giai đoạn 1 trên một công ty phát triển**
- Kiểm tra chẩn đoán, ROI posterior và prior predictive của log ROI.
- Đo thời gian fit để ước lượng thời gian cho cả 28 công ty.
- Xong khi: một công ty fit sạch, và đầu ra lưu đúng định dạng ở mục 4.

**Bước 4. Chạy giai đoạn 1 cho cả 28 công ty**
- Chạy nền, mỗi công ty một file kết quả, nên chạy lại được từng công ty.
- Công ty không hội tụ thì đánh dấu, không bỏ âm thầm.
- Xong khi: có đầu ra cho 28 công ty × kênh, kèm bảng chẩn đoán.

**Bước 5. Giai đoạn 2 và leave-one-company-out trên 28 công ty**
- Kiểm tra commit chốt trước đã có (mục 3).
- Loại prior theo mục 5.1, dựng mô hình theo mục 5.2.
- Kiểm tra trên dữ liệu giả lập rằng mô hình khôi phục được μ và σ.
- Chạy đánh giá ở mục 7.1–7.4 và phân tích độ nhạy ở mục 8.
- Xong khi: có bảng hiệu chỉnh theo kênh, so sánh với prior mặc định, và kết luận prior học được tốt hơn prior mặc định hay không.

**Bước 6. Xuất file prior**
- Chạy giai đoạn 2 trên cả 28 công ty và ghi ra `outputs/learned_priors.yaml`, theo ngành × kênh. Đầu file ghi rõ định nghĩa doanh thu (mục 5.3).
- Xong khi: có file prior kèm báo cáo đánh giá của bước 5.

**Bước 7. Nối vào backend (quyết riêng, chỉ khi bạn đồng ý)**
- Chép file prior vào `configs/`, và cho Bước 3 của app đọc theo ngành của dự án. Chỉ dùng khi dự án tính doanh thu theo cùng định nghĩa (giá gốc − giảm giá). Thiếu hoặc khác định nghĩa thì quay về `HIERARCHICAL_PRIOR`.
- Không cần cài PyMC-Marketing vào backend.

## 13. Tài liệu tham khảo

- Wang, Y., Jin, Y., Sun, Y., Chan, D. & Koehler, J. (2017). *A Hierarchical Bayesian Approach to Improve Media Mix Models Using Category Data.* Google. Gộp nhiều nhãn hàng cùng ngành để làm prior cho MMM. https://research.google/pubs/a-hierarchical-bayesian-approach-to-improve-media-mix-models-using-category-data/
- Lunn, D., Barrett, J., Sweeting, M. & Thompson, S. (2013). *Fully Bayesian hierarchical modelling in two stages, with application to meta-analysis.* JRSS Series C, 62(4), 551–572. Cơ sở cho cách hai giai đoạn và việc loại prior của giai đoạn 1. Đã đọc toàn văn mục 3.2.2 (12/11/2026). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3814003/
- DerSimonian, R. & Laird, N. (1986). *Meta-analysis in clinical trials.* Controlled Clinical Trials, 7, 177–188. Meta-analysis hiệu ứng ngẫu nhiên. Chưa tra lại số trang.
- Rubin, D. B. (1981). *Estimation in parallel randomized experiments.* Journal of Educational Statistics, 6(4). Ví dụ "8 trường học". Chưa tra lại số trang.
- Cawley, G. C. & Talbot, N. L. C. (2010). *On over-fitting in model selection and subsequent selection bias in performance evaluation.* Journal of Machine Learning Research, 11. Chọn mô hình theo kết quả đánh giá chéo làm ước lượng hiệu năng bị lạc quan. Chưa đọc lại toàn văn.
- Sethuraman, R., Tellis, G. & Briesch, R. (2011). *How Well Does Advertising Work? Generalizations from Meta-Analysis of Brand Advertising Elasticities.* Journal of Marketing Research, 48, 457–471.
- Google Meridian, ModelSpec (`media_prior_type='roi'`): https://developers.google.com/meridian/reference/api/meridian/model/spec/ModelSpec
- Hooten, M. B., Johnson, D. S. & Brost, B. M. (2021). *Making Recursive Bayesian Inference Accessible.* The American Statistician, 75(2), 185–194. Tổng quát hóa cách dùng posterior từng phần làm đề xuất cho mô hình đầy đủ. Mới đọc phần tóm tắt (arXiv 1807.10981).
- Kallioinen, N., Paananen, T., Bürkner, P.-C. & Vehtari, A. (2023). *Detecting and diagnosing prior and likelihood sensitivity with power-scaling perturbations.* Statistics and Computing, 34, 57. doi:10.1007/s11222-023-10366-5. Cơ sở cho phân tích độ nhạy theo prior và likelihood.
- Hoffman, M. D. & Gelman, A. (2014). *The No-U-Turn Sampler.* JMLR, 15, 1593–1623; Betancourt, M. (2017). *A Conceptual Introduction to Hamiltonian Monte Carlo*, mục 6.2. Cơ sở cho việc tăng target_accept để giảm divergence.
- Gelman, A. (2005). *Analysis of variance — why it is more important than ever.* The Annals of Statistics, 33(1). Thành phần phương sai, co theo nhóm.
- Gelman, A. (2006). *Prior distributions for variance parameters in hierarchical models.* Bayesian Analysis, 1(3), 515–534. Prior cho τ khi ít nhóm. Đã đọc toàn văn.
- Gelman, A., Carlin, J. B., Stern, H. S., Dunson, D. B., Vehtari, A. & Rubin, D. B. (2013). *Bayesian Data Analysis*, 3rd ed. CRC Press. Mục 1.2, 5.2, 5.4, 5.7.
- Browne, W. J., Goldstein, H. & Rasbash, J. (2001). *Multiple membership multiple classification (MMMC) models.* Statistical Modelling, 1, 103–124. Định nghĩa mô hình phân loại chéo.
- Betancourt, M. & Girolami, M. (2013). *Hamiltonian Monte Carlo for hierarchical models.* arXiv:1312.0906. Tham số hóa có tâm và không tâm.
- Röver, C. và cộng sự (2021). *On weakly informative prior distributions for the heterogeneity parameter in Bayesian random-effects meta-analysis.* Research Synthesis Methods. doi:10.1002/jrsm.1475.
