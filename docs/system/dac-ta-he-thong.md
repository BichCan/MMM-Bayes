# Đặc tả luồng xử lý, cơ chế và thuật toán — MMM Lab (BayesMix)

Phiên bản mô tả: nhánh `frontend`, commit `aa2211f` cộng các thay đổi chưa commit trong cây làm việc (gửi email xác minh / quên mật khẩu), kiểm tra ngày 26/11/2026. Mọi số liệu, ngưỡng và công thức dưới đây đọc trực tiếp từ mã nguồn; tên tệp ghi kèm để đối chiếu.

---

## 0. Tóm tắt

Người dùng đi qua **6 bước** cho mỗi dự án:

| # | Bước (UI) | `project_steps.step` | Service chính | Kết quả |
|---|---|---|---|---|
| 1 | Tải tệp & ánh xạ | `upload_mapping` | `datasets_service`, `csv_inspect` | Tệp gốc + vai trò cột + nhóm kênh |
| 2 | Chất lượng dữ liệu | `data_quality` | `quality_service`, `quality_frame` | Chuỗi phiên bản dữ liệu đã sửa (Parquet), hoàn tác thao tác gần nhất |
| 3 | Đặc trưng | `feature_engineering` | `features_service`, `features_frame`, `priors` | Sự kiện lịch, quyết định đổi chế độ, adstock/bão hòa/prior ROI từng kênh |
| 4 | Mô hình | `modeling` | `model_config`, `model_service`, `fit_runner`, `pipeline/modeling` | Lần fit Bayes (PyMC/NUTS) chạy nền + chẩn đoán |
| 5 | Báo cáo | `reporting` | `report_service`, `report_pdf` | ROI, mROI, phân rã doanh thu, đường phản hồi, PDF |
| 6 | Tối ưu ngân sách | `optimization` | `optimize_service`, `pipeline/optimization/budget_allocation` | Phân bổ đề xuất, mô phỏng, kịch bản |

Ngoài luồng chính: xác thực & email, khu quản trị (danh mục prior, hàm biến đổi, sampler), lưu trữ tệp (local/R2/S3), nhật ký hoạt động, và nghiên cứu **học prior ROI offline** (hai giai đoạn, `research/prior_learning`).

---

## 1. Kiến trúc tổng thể

```
Trình duyệt (React 18 + Vite + Tailwind, webapp/)
   │  fetch /api/... (cookie phiên mmm_session), SSE /api/jobs/{id}/events
   ▼
API FastAPI (src/api/app.py)  ──►  services/  ──►  database/repositories  ──►  PostgreSQL
   │                                   │
   │                                   └──► file_storage (local | r2 | s3)
   │
   └── ghi job vào bảng pipeline_runs (hàng đợi)
                    ▲
Worker (src/worker.py) ── claim job ── fit_runner ── engine PyMC ── ghi kết quả (DB + storage)
```

- **API**: FastAPI + `SessionMiddleware` (cookie `mmm_session`, ký bằng `SESSION_SECRET` ≥ 32 ký tự, hạn 8 giờ, `SameSite=Lax`, `Secure` khi `COOKIE_SECURE=true`). Mỗi nhóm chức năng là một router (`projects`, `datasets`, `quality`, `features`, `model`, `report`, `optimize`, `files`, `activity`, `settings`, `dashboard`, `overview`, `account_email`, `admin/*`). Endpoint chỉ gọi service, không gọi DB trực tiếp.
- **Lỗi**: `ApiError(message, status)` → JSON `{"error": ...}`; lỗi DB được chuyển thành thông báo thân thiện; lỗi validate Pydantic → 422 với câu tiếng Việt chung.
- **DB**: PostgreSQL qua `psycopg2`, nhóm kết nối dùng lại (`DB_POOL_MAX`, mặc định 10). Một repository cho mỗi bảng.
- **Worker**: tiến trình riêng (`uv run python -m src.worker`), lấy job từ `pipeline_runs`. API và worker có thể ở hai máy khác nhau khi dùng chung DB và kho tệp R2/S3.
- **Frontend**: lớp `webapp/src/api/client.js` khai báo endpoint bằng `endpoint({method, path, implemented, mock})`; `VITE_API_MOCKS=auto|off|on` quyết định gọi API thật hay dữ liệu giả. 401 ở bất kỳ request nào (ngoài `/api/auth/*`) gọi `onUnauthorized` một lần để đưa về trang đăng nhập.

### 1.1. Máy trạng thái của bước (`project_steps`)

- Trạng thái: `not_started`, `in_progress`, `done`, `stale`, `error`.
- Bước hiện tại của dự án = bước đầu tiên chưa `done` (hết thì là bước cuối).
- **Lan truyền "cũ" (stale)**: `ProjectStepRepository.set_status(step, "done")` trong cùng transaction chuyển mọi bước **sau** đang `done` thành `stale` (thông báo “Bước X đã thay đổi kết quả”). Kết quả cũ vẫn được giữ; UI gắn nhãn và gợi ý chạy lại.
- Mỗi dòng bước có thể ghi `dataset_id` (phiên bản dữ liệu bước đó dùng) và `run_id` (job fit).

---

## 2. Xác thực, phiên và bảo mật tài khoản

### 2.1. Đăng ký / đăng nhập

- **Đăng ký** `POST /api/auth/register`: email chuẩn hóa (trim + lower, regex `^[^\s@]+@[^\s@]+\.[^\s@]+$`), họ tên 1–120 ký tự, mật khẩu **12–128 ký tự**. Trùng email → 409. Thành công: xóa phiên cũ, đặt `session["user_id"]`, gửi thư xác minh bằng `BackgroundTasks` (sau khi đã trả lời).
- **Băm mật khẩu**: PBKDF2-HMAC-SHA256, **600.000 vòng**, muối 16 byte ngẫu nhiên; định dạng `pbkdf2_sha256$<vòng>$<salt_b64>$<hash_b64>` (`src/database/security.py`).
- **Đăng nhập** `POST /api/auth/login`: kiểm tra giới hạn trước → sai thì ghi nhận thất bại theo email và IP, trả 401 với câu chung “Email hoặc mật khẩu không chính xác” (không lộ email có tồn tại hay không) → đúng thì xóa bộ đếm của email và tạo phiên mới (chống session fixation).
- `GET /api/auth/me` trả người dùng hiện tại; phiên trỏ tới tài khoản không còn → xóa phiên, 401.

### 2.2. Giới hạn số lần (`src/services/rate_limit.py`)

Thuật toán **cửa sổ trượt trong bộ nhớ**: mỗi khóa giữ một `deque` các mốc thời gian thất bại; khi kiểm tra thì bỏ các mốc ra khỏi cửa sổ; đủ ngưỡng thì trả thời gian phải chờ = (mốc cũ nhất + cửa sổ − bây giờ). Quá 10.000 khóa thì quét dọn khóa hết hạn. Có khóa `threading.Lock`.

| Hành động | Mặc định | Biến môi trường |
|---|---|---|
| Đăng nhập sai theo email | 5 lần / 15 phút | `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` |
| Đăng nhập sai theo IP | 30 lần / 15 phút | `LOGIN_MAX_FAILURES_PER_IP` |
| Nhập sai mật khẩu hiện tại (đổi mật khẩu/email) | theo user | như trên |
| Quên mật khẩu theo email | 3 / 15 phút (vượt vẫn trả 200, không gửi) | `PASSWORD_RESET_MAX_PER_EMAIL` |
| Quên mật khẩu theo IP | 20 / 15 phút (429 + `Retry-After`) | `PASSWORD_RESET_MAX_PER_IP` |
| Gửi lại thư xác minh | 1 / 60 s và 5 / giờ | `VERIFY_RESEND_*` |

IP lấy từ `X-Forwarded-For` (phần tử đầu) chỉ khi `TRUST_PROXY` bật. Giới hạn: bộ đếm riêng từng tiến trình, chạy nhiều worker uvicorn thì ngưỡng thực tế nhân lên.

### 2.3. Email xác minh và đặt lại mật khẩu (`email_auth_service`, `mailer`)

- Token = `secrets.token_urlsafe(32)`, chỉ nằm trong liên kết; DB (`auth_tokens`) lưu **SHA-256** của token.
- Hạn: đặt lại mật khẩu 30 phút, xác minh email 24 giờ.
- Dùng một lần: `UPDATE ... WHERE used_at IS NULL RETURNING` → hai lần bấm đồng thời chỉ một lần thành công. Phát token mới vô hiệu các token chưa dùng cùng loại.
- `POST /api/auth/password-reset` **luôn** trả `200 {"ok": true}`; việc tra tài khoản và gửi thư chạy sau khi trả lời nên thời gian phản hồi không lộ thông tin. Đặt mật khẩu mới: đánh dấu email đã xác minh, vô hiệu link khác, xóa khóa đăng nhập sai.
- `mailer`: SMTP (Gmail, Resend…) hoặc chế độ console khi phát triển; cấu hình thiếu chỉ ghi log khi khởi động. Chi tiết: `docs/system/email.md`.

---

## 3. Bước 1 — Tải tệp và ánh xạ cột

### 3.1. Luồng

```
POST /api/files (CSV) → upload_file → storage.save → tạo dòng datasets
                      → _inspect: sniff + read_frame + profile → datasets.status=ready|failed, dataset_columns
POST /api/projects/{id}/datasets (attach_file) → gắn tệp vào dự án
GET  /api/projects/{id}/dataset                → cột + ánh xạ đã lưu, hoặc ánh xạ GỢI Ý
PUT  /api/projects/{id}/mapping (put_mapping)  → lưu vai trò; step upload_mapping = done
POST/PUT/DELETE .../channel-groups             → nhóm kênh
```

### 3.2. Kiểm tra tệp

- Chỉ nhận `.csv`, không rỗng, tối đa **50 MB** (413 khi quá).
- Lưu nội dung qua `file_storage` (khóa `user_<id>/<12 ký tự ngẫu nhiên>_<tên đã làm sạch>`), DB lưu metadata + SHA-256 của tệp.

### 3.3. Nhận diện định dạng (`csv_inspect.sniff`)

1. Đọc 100 KB đầu. Thử lần lượt bảng mã: kết quả `detect_encoding` → `utf-8-sig` → `utf-8` → `latin-1`. Ký tự nhiều byte bị cắt ở cuối cửa sổ 100 KB không bị coi là lỗi.
2. Dấu phân cách: `csv.Sniffer` trên 5 dòng đầu với tập `, ; \t |`; thất bại thì chọn ký tự xuất hiện nhiều nhất.
3. `read_frame`: `pd.read_csv`, làm sạch tên cột; lỗi nếu chỉ có 1 cột (sai dấu phân cách) hoặc không có dòng dữ liệu.

### 3.4. Hồ sơ cột (`profile`) và suy kiểu (`kind_of`)

- `number`: dtype số của pandas.
- `date`: ≥ 90% của tối đa 200 mẫu khớp mẫu ngày (`\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}`), **hoặc** tên cột chứa `date|day|ngay|time` và giá trị ngắn ≤ 32 ký tự; đồng thời ≥ 95% giá trị parse được thành ngày. Parse: nếu > 90% giá trị dạng ISO `yyyy-mm-dd` thì không dayfirst, ngược lại **dayfirst** (dd/mm/yyyy).
- Còn lại: `text`.
- Thống kê lưu vào `dataset_columns`: số thiếu, % thiếu, số giá trị khác nhau, min/max (ngày ISO hoặc số), mean, std.

### 3.5. Gợi ý ánh xạ (`suggest_mapping`)

Theo tên cột đã chuẩn hóa (chữ thường, ký tự lạ → `_`):

- Ngày: cột kiểu ngày có tên chứa từ khóa ngày; không có thì cột ngày đầu tiên.
- Giảm giá: cột số chứa `discount|giam_gia|giamgia`.
- Kênh chi tiêu: cột số chứa `spend|cost|chi_tieu|chitieu` và **không** chứa `competitor|doi_thu|doithu` (chi của đối thủ không phải kênh của doanh nghiệp). Nhãn kênh = tên cột bỏ hậu tố `_spend/_cost`, viết hoa chữ đầu.
- Doanh thu: cột số còn lại chứa `revenue|doanh_thu|doanhthu|sales|original_price|gross`.

Gợi ý chỉ hiển thị; người dùng phải xem và lưu.

### 3.6. Lưu ánh xạ (`put_mapping`)

Kiểm tra: bắt buộc có Ngày, Doanh thu và ≥ 1 kênh; cột phải tồn tại; kiểu khớp vai trò (ngày→`date`, còn lại→`number`); một cột chỉ một vai trò; tên kênh không rỗng, không trùng (không phân biệt hoa thường).

Lưu trong **một transaction**: vai trò `date`, `gross_price` (UI “Doanh thu”), `discount` tùy chọn, `channel` kèm `channel_name`. Đổi tên qua giá trị tạm `__tmp_<id>` để hai kênh đổi tên cho nhau không vướng ràng buộc duy nhất. Nhóm kênh còn < 2 thành viên bị xóa.

Nếu tập cột theo vai trò thay đổi so với lần lưu trước → **xóa toàn bộ bản sửa của Bước 2** (`reset_project_quality`), vì bản sửa gắn với cột đã ánh xạ.

**Cảnh báo kênh chi nhỏ (B5/D50)**: kênh có tỷ trọng chi trong tổng chi **dưới 0,1 %** (`engine.drop_channel_below_share` trong `configs/model_config.yaml`) được trả về để UI gợi ý xóa; không tự xóa. Cùng quy tắc với bước fit (§6.4).

### 3.7. Nhóm kênh

Gộp ≥ 2 kênh thành một cột tổng (tên `column_name` sinh từ slug). Nhóm ở trạng thái `applied` thay các kênh thành viên khi đưa vào mô hình (`effective_channels` = kênh không thuộc nhóm + nhóm đã áp dụng). Nhóm kênh không nhận prior học được.

---

## 4. Bước 2 — Chất lượng dữ liệu

### 4.1. Bảng làm việc

`prepare_original`: thêm cột `__row` (số thứ tự dòng trong tệp gốc, **ổn định**), đổi ngày sang text ISO, ép các cột số bằng `to_numeric(errors="coerce")`.

**Doanh thu thực thu** = doanh thu gộp − giảm giá (giảm giá trống = 0) khi có cột giảm giá; không có thì chính cột doanh thu.

**Bước thời gian** (`infer_step`) = **mode** của khoảng cách giữa các ngày liên tiếp (1 = ngày, 7 = tuần, khác = “kỳ N ngày”).

### 4.2. Các kiểm tra

| Nhóm | Thuật toán | Chặn sang bước sau? |
|---|---|---|
| Cấu trúc — trùng ngày | Nhóm theo ngày, > 1 dòng | **Có** |
| Cấu trúc — giá trị âm | Chi tiêu / giảm giá < 0 | **Có** |
| Giá trị thiếu | Ô trống trong cột số đã ánh xạ | **Có** |
| Kỳ bị thiếu | `date_range(min, max, freq=step)` trừ tập ngày có | **Có** |
| Doanh thu | Không có kỳ nào > 0, hoặc còn kỳ doanh thu thiếu | **Có** |
| Ngoại lai | Cửa sổ trượt (dưới) | Không (chỉ cảnh báo) |
| Độ tin cậy | 4 chỉ số (dưới) | Không |

**Độ tin cậy (`reliability`)**:
- Độ dài chuỗi: khuyến nghị ≥ **365 ngày**.
- Kênh dùng được: kênh chiếm > 1 % tổng chi (chi âm tính là 0); cần ≥ 1 kênh, vì mô hình fit được với một kênh để đo ROI riêng kênh đó.
- Liên tục: số kỳ thiếu và đoạn thiếu dài nhất.
- Doanh thu thực thu ≤ 0: số ngày và tỷ lệ, kèm nút nhảy tới dòng đầu tiên.

**Phát hiện ngoại lai (`outliers`)** — vector hóa bằng `rolling` của pandas, cửa sổ **±14 kỳ** (độ rộng 29), có tâm, chỉ tính ô không trống và không âm, cần ≥ 10 giá trị trong cửa sổ:

- Phương pháp **IQR** (mặc định, k = 3): ngoại lai khi `x > Q3 + k·(Q3 − Q1)` **và** `x > 1,5 × trung vị cửa sổ`. Phân vị nội suy tuyến tính như `np.percentile`.
- Phương pháp **MAD**: `|x − trung vị| / (1,4826·MAD) > k` (MAD = 0 thay bằng 1e-9).
- Cột doanh thu: chỉ đánh dấu giá trị **âm** (gợi ý “hoàn hàng lớn?”), giá trị điển hình = trung vị cửa sổ của các giá trị dương. Cột giảm giá: bỏ qua.
- Gợi ý: tỷ số `x / trung vị ≥ 20` → “nhiều khả năng lỗi nhập (thừa số 0)”, ngược lại “kiểm tra lại nguồn”.

### 4.3. Thao tác sửa = bản vá (patch)

Mỗi thao tác được **lập kế hoạch** trước (`plan_action`, có `dry_run` để xem tác động) thành một patch:

```json
{"cells": [{"row_id", "col", "before", "after"}], "deleted": [row_id], "inserted": [row]}
```

| Thao tác | Cách tính |
|---|---|
| `fill_zero` / `fill_mean` / `fill_median` | Điền 0 / trung bình / trung vị của cột (làm tròn 2 chữ số) vào ô trống |
| `interpolate` | Nội suy tuyến tính theo thứ tự ngày, `limit_direction="both"` |
| `delete_rows` | Xóa dòng chỉ định + dòng có ô trống ở cột chọn |
| `merge_duplicates` | Cộng các dòng cùng ngày vào dòng đầu, xóa các dòng còn lại |
| `keep_first` | Giữ dòng đầu, xóa các dòng trùng ngày |
| `set_value` | Đặt các ô về một số |
| `replace_median` | Thay ngoại lai bằng trung vị cửa sổ |
| `clip` | Cắt về `trung vị × clip_factor` (mặc định 3) |
| `keep` | Đánh dấu giữ nguyên ngoại lai (không đổi dữ liệu, ẩn khỏi danh sách) |
| `fill_missing_dates` | Chèn kỳ thiếu: doanh thu nội suy tuyến tính theo ngày giữa kỳ trước và kỳ sau (thiếu một phía thì lấy kỳ trước, không có thì 0), chi tiêu = 0 |
| `edit_cells` | Sửa tay trong bảng dữ liệu (sửa ô / xóa dòng) |

Dòng chèn mới nhận `row_id` chưa từng dùng (kể cả trong các thao tác đã hoàn tác).

### 4.4. Phiên bản dữ liệu và hoàn tác

- **Tệp gốc không bao giờ bị sửa.** Mỗi thao tác ghi một **phiên bản Parquet mới** (dòng `datasets` có `parent_dataset_id`) và một dòng `data_fixes` (patch + bộ chọn + tóm tắt, `from_dataset_id → to_dataset_id`).
- Phiên bản dự án đang dùng = `project_steps.dataset_id` của bước `data_quality`.
- **Chỉ hoàn tác thao tác gần nhất** (nút “Hoàn tác” ngay trong thông báo “Đã áp dụng” và ở thao tác mới nhất trong “Lịch sử xử lý”): đánh dấu `undone_at`, bản làm việc lùi về phiên bản **trước** thao tác đó; không phát lại patch nào. Muốn lùi xa hơn thì hoàn tác lần lượt; thao tác cũ hơn bị từ chối (`409`). Sửa lẻ từng ô thì người dùng tự sửa lại trong bảng dữ liệu.
- Dữ liệu Bước 2 đổi (sửa hoặc hoàn tác) → xóa các quyết định đổi chế độ doanh thu của Bước 3 (`clear_revenue_decisions`), vì phát hiện có thể đổi theo.
- Xuất dữ liệu đã xử lý: CSV (UTF-8 có BOM để Excel đọc đúng tiếng Việt) hoặc Parquet.
- `complete`: từ chối (409) khi còn lỗi cấu trúc, doanh thu chưa sẵn sàng hoặc còn ô/kỳ thiếu.

---

## 5. Bước 3 — Đặc trưng

### 5.1. Chuỗi phân tích

`period_series`: gộp theo ngày (cộng các dòng trùng, `sum(min_count=1)`), doanh thu thực thu và **tổng chi mọi kênh** (âm → 0). Dùng chung cho phát hiện ngày gai và đổi chế độ.

### 5.2. Ngày gai doanh thu (`detect_spikes`)

- Ma trận cửa sổ trượt `sliding_window_view` độ rộng 2·14+1, bỏ chính điểm đang xét, bỏ giá trị ≤ 0.
- Mức nền = trung vị lân cận (cần ≥ 10 giá trị). Gai khi **doanh thu / mức nền − 1 ≥ 45 %**.
- Kèm: robust z = (x − nền) / (1,4826 · MAD lân cận); tỷ số chi = chi ngày đó / trung bình chi 28 kỳ trước; `spend_high` khi tỷ số ≥ 2,5; tên sự kiện lịch nếu ngày rơi vào một sự kiện đang bật.
- Chỉ để tham khảo: ngày gai **không** còn là quyết định riêng; nếu là sự kiện thật, người dùng thêm sự kiện lịch kiểu “một lần” (G5).

### 5.3. Đổi chế độ doanh thu (`detect_regimes`)

- Độ rộng w = clamp(n/6, 6, 26) kỳ; cần n ≥ 3w.
- Với mỗi điểm k: điểm số = trung vị(w kỳ sau) / trung vị(w kỳ trước) − 1 (trung vị cần ≥ w/2 giá trị).
- Duyệt theo |điểm số| giảm dần, dừng khi < **25 %**; nhận điểm nếu cách các điểm đã chọn ≥ 2w **và** kiểm tra lại trên cửa sổ rộng 2w cùng dấu, độ lớn ≥ 20 %. Tối đa 3 điểm, gán nhãn A, B, C.
- Ngữ cảnh: % thay đổi doanh thu và chi so với cùng kỳ năm trước (thiếu thì so w kỳ trước).
- Người dùng quyết định: `keep` (giữ) hoặc `regime_shift` kèm ngày bắt đầu → lưu `revenue_anomalies`. Chỉ quyết định `regime_shift` đi vào mô hình (biến bậc thang §6.4).

### 5.4. Sự kiện lịch

Bốn kiểu quy tắc, kéo dài 1–30 ngày:

| Kiểu | Ví dụ | Cách tính ngày |
|---|---|---|
| `fixed` | 4/7 hằng năm | `date(năm, tháng, ngày)` |
| `nth_weekday` | Thứ Năm thứ 4 tháng 11 + 1 ngày | Ngày thứ n (1–4 hoặc “cuối”) của thứ trong tuần, cộng `offset_days` |
| `lunar` | Tết 1/1 âm lịch | Đổi âm → dương theo **thuật toán Hồ Ngọc Đức**, múi giờ UTC+7 (`src/services/lunar.py`, tháng giao hội 29,530588853 ngày) |
| `once` | Khuyến mãi một lần | Từ `start_date`, chỉ trong năm có ngày đó |

Mặc định khi dự án vào Bước 3 lần đầu: Black Friday, Thanksgiving–Cyber Monday (của nghiên cứu), Christmas, Memorial Day, Labor Day, 4/7 — **tất cả ở trạng thái tắt** (B1); người dùng bật nếu doanh nghiệp có tham gia. Xem trước ngày của 2024–2026.

### 5.5. Adstock, bão hòa và prior của từng kênh

- Mặc định mọi kênh: adstock `geometric`, lag tối đa **28** kỳ, bão hòa `hill`, prior ROI nguồn `learned` (mặc định có thể đổi trong danh mục admin).
- Kiểm tra: lag 1–60; mã hàm phải đang **bật** trong danh mục admin (rỗng thì theo registry của engine).
- Prior ROI là **LogNormal(μ, σ)**. Từ trung vị và HDI 94 %: `μ = ln(median)`, `σ = (ln(hdi_high) − ln(hdi_low)) / (2 · 1,881)`.

**Chọn prior ROI (`priors.resolve_roi_prior`)** — thứ tự ưu tiên:

1. `manual`: người dùng nhập median, hdi_low < median < hdi_high (đều > 0) → luôn thắng.
2. `default`: prior mặc định đang bật trong danh mục admin; không có thì hằng số **median 2,0, HDI 1,2–3,1**.
3. `learned` (mặc định): dùng prior học được nếu **tất cả** điều kiện sau thỏa, ngược lại dùng mặc định và ghi `fallback_reason`:
   - có bảng prior học được (danh mục admin đang bật, dự phòng là `configs/priors/learned_priors_export.csv`);
   - kênh không phải nhóm gộp;
   - tên cột hoặc tên kênh khớp **đúng một** kênh học được theo `channel_keywords` (mỗi cách khớp là danh sách từ phải cùng có; từ < 4 ký tự như `fb`, `ig` phải là một từ riêng; chỉ “meta” hoặc “google” không khớp gì);
   - tỷ trọng chi của kênh ≥ **1 %** (`learned_prior_min_share`);
   - ngành của dự án có trong bảng (không dùng dòng “(khác)”, B2);
   - có dòng (ngành, kênh).

Xem trước: mật độ LogNormal trên trục thường (0 … 1,25 × cận trên HDI lớn nhất) và trục log (cận dưới/2 … cận trên×2, vẽ mật độ của ln ROI).

---

## 6. Bước 4 — Mô hình

### 6.1. Cấu hình và xác nhận

`build_spec` chụp mọi thứ engine cần (trừ số liệu):

```
dataset_id (phiên bản dữ liệu Bước 2), roles, step_days,
channels: [{id, name, group, columns, adstock, max_lag, saturation, roi_prior,
            roi_prior_resolved {source, mu, sigma, median, hdi_low, hdi_high, ...},
            param_priors {tham số → {distribution, params}}}],
prior_file_sha256, calendar (sự kiện đang bật), regime, sampler (profile admin hoặc YAML)
```

- `config_hash` = hash ổn định của spec. Người dùng **xác nhận** đúng hash đang thấy (`model_config_confirmations`).
- `start_fit` từ chối (409) nếu chưa xác nhận, hash đã đổi, hoặc dự án đang có job `queued/running/cancelling`.
- Snapshot lưu vào job và `models` kèm ngưỡng chẩn đoán từ Cài đặt → lần fit cũ **tái lập được** dù admin sửa danh mục sau đó.
- Ước lượng thời gian hiển thị: `max(3, 2 + 2 × số kênh)` phút.

### 6.2. Hàng đợi và worker

```
API: enqueue(pipeline_runs, status=queued) → tạo models(status=pending) → gắn entity_id
Worker (vòng lặp 2 s):
  mỗi 60 s: fail_stale(300 s)        # job không heartbeat > 300 s → failed, không tự chạy lại
  claim_next: UPDATE ... WHERE run_id = (SELECT ... WHERE status='queued'
              ORDER BY queued_at FOR UPDATE SKIP LOCKED LIMIT 1)  → running; models → training
  run_job
```

- `FOR UPDATE SKIP LOCKED` cho phép nhiều worker chạy song song mà không lấy trùng job.
- Nếu worker lấy job trước khi API kịp gắn `entity_id`, nó đọc lại tối đa 20 lần × 0,25 s.
- **Heartbeat**: luồng nền gửi mỗi 30 s (`configs/worker.yaml`) — cần vì biên dịch mô hình có thể chạy nhiều phút không có callback. Heartbeat trả về cờ hủy; `None` nghĩa là worker không còn sở hữu job → dừng.
- **Tiến độ**: 5 chặng có trọng số — Chuẩn bị dữ liệu 10 %, Khởi động sampler 15 %, Lấy mẫu 55 %, Tính kết quả 10 %, Chẩn đoán 10 %. Callback của PyMC chạy mỗi draw; gửi lên DB tối đa 1 lần/giây/chặng, kèm số divergence.
- **Hủy**: người dùng gọi cancel → job `cancelling` → heartbeat kế tiếp trả cờ → callback ném `FitCancelled`.
- **Kết thúc**: `FitError` (lỗi do dữ liệu/cấu hình: có `category`, bước cần quay lại, đối tượng) hoặc lỗi bất ngờ (thông báo chung + 12 dòng cuối traceback, đã bỏ đường dẫn máy chủ). Thành công → `models.status = ready` nếu chẩn đoán đạt, ngược lại `not_converged`. Bước `modeling` được cập nhật tương ứng; nhật ký hoạt động ghi kết thúc.
- **Engine**: `MMM_ENGINE=pymc` (mặc định) hoặc `fake` (đi qua các chặng, không lưu ROI — dùng thử hàng đợi). `MMM_SAMPLER=fast` dùng profile nhanh.
- **Theo dõi phía giao diện**: SSE `GET /api/jobs/{id}/events` (server đọc trạng thái mỗi 1 s, chỉ gửi khi thay đổi, dừng khi job kết thúc); mất kết nối SSE thì hỏi định kỳ 4 s; bảng lịch sử fit làm mới mỗi 3 s khi đang chạy.

### 6.3. Chuẩn bị dữ liệu (`fit_runner.build_fit_data`)

Đọc phiên bản dữ liệu trong spec → mỗi kỳ: doanh thu thực thu, chi mỗi kênh hiệu dụng = tổng các cột thành viên (trống → 0, âm → 0); gộp theo ngày, sắp xếp.

### 6.4. Ma trận thiết kế (`pipeline/modeling/design.py`)

Kiểm tra (lỗi → `FitError` chỉ về bước cần sửa):
- ≥ **20 kỳ**; doanh thu không còn thiếu; có ít nhất một kỳ doanh thu dương.
- Kênh có tổng chi > 0 nhưng **< 0,1 %** tổng chi bị **loại khỏi mô hình** (D50), ghi vào `skipped_components`.
- Kênh còn lại có tổng chi = 0 hoặc không đổi ở mọi kỳ → lỗi “không có biến động chi tiêu”.

Chuẩn hóa:
- `y = doanh thu / y_scale`, `y_scale` = **trung vị các giá trị doanh thu dương**.
- Chi mỗi kênh chia cho **chi lớn nhất** (peak) của kênh.

Thành phần nền (controls):
- **Trend** tuyến tính từng khúc: nút cách nhau ~**120 ngày**, hàm mũ (hat function) nội suy giữa các nút; **nút đầu neo bằng 0** để hệ số chặn là mức nền đầu cửa sổ, không lẫn với trend (D51).
- **Mùa vụ năm**: Fourier theo `dayofyear`, chu kỳ 365,25; bậc 3 nếu dữ liệu ≥ 2 năm, bậc 2 nếu ≥ 1 năm, không có nếu < 1 năm.
- **Mùa vụ tuần**: Fourier bậc 2, chu kỳ 7 — chỉ khi dữ liệu theo ngày.
- **Sự kiện lịch đang bật**: biến 0/1 = 1 khi kỳ [d, d+step) chứa một ngày của sự kiện; sự kiện không rơi vào dữ liệu bị bỏ qua (ghi vào `skipped`).
- **Đổi chế độ**: biến bậc thang = 1 từ ngày bắt đầu (bỏ nếu phủ 0 % hoặc 100 % chuỗi).
- Độ lệch chuẩn prior: Fourier 0,1; sự kiện/đổi chế độ 0,3.

Mỗi kênh giữ ma trận trễ `lagged (n × max_lag)`: cột l là chi trễ l kỳ, đệm 0.

### 6.5. Mô hình Bayes (`pipeline/modeling/model.py`)

```
base_t  = intercept + Σ_j trend_w_j · B_tj + Σ_m control_m · X_tm
mu_t    = base_t + Σ_c contrib_c,t
y_t     ~ StudentT(ν, mu_t, σ_rel · max(base_t, 0,05))
```

**Adstock** (trọng số chuẩn hóa tổng = 1 theo lag l = 0 … L−1):
- Geometric: `w(l) = α^l / Σ α^l`
- Weibull: `w(l) = exp(−((l + ε)/scale)^shape) / Σ`

`adstock_c = lagged_c · w`, rồi chia cho peak của kênh.

**Bão hòa** f(x) ∈ [0, 1]:
- Hill: `f(x) = x^slope / (x^slope + ec^slope)` (ε = 1e-8 để đạo hàm tại 0 xác định)
- Logistic: `f(x) = (1 − e^(−λx)) / (1 + e^(−λx))`

**Tham số hóa theo ROI** (điểm cốt lõi):

```
contrib_c,t = ROI_c · (Tổng chi_c / y_scale) · f_c,t / Σ_t f_c,t
```

Hình dạng `f / Σf` cộng lại bằng 1 theo thời gian, nên tổng đóng góp của kênh trên cả cửa sổ = ROI × tổng chi, đúng nghĩa ROI = doanh thu tăng thêm / chi tiêu. Nhờ vậy prior đặt thẳng lên ROI (đơn vị không phụ thuộc tiền tệ, so sánh được giữa công ty).

**Prior**:

| Tham số | Prior |
|---|---|
| intercept | Normal(0,5; 0,5) |
| trend_w (L−1 nút) | Normal(0; 0,3) |
| control | Normal(0; 0,1 Fourier / 0,3 sự kiện) |
| ROI_c | LogNormal(μ_c, σ_c) — từ Bước 3 (§5.5) |
| α geometric | Beta(2, 2) |
| shape, scale Weibull | Gamma(2, 1), Gamma(2, 0,5) |
| ec Hill (EC50, thang đã chia peak) | Beta(2, 2) |
| slope Hill | Gamma(3, 2) |
| λ logistic | Gamma(3, 1) |
| ν | 1 + Gamma(2; 0,1) |
| σ_rel | HalfNormal(0,3) |

Prior của tham số adstock/bão hòa lấy từ danh mục admin (đã chụp vào spec), không có thì từ registry; kiểm tra phân phối hợp miền giá trị (`unit` hoặc `positive`).

Lý do likelihood Student-t với σ tỷ lệ theo mức nền: chịu được ngày gai, và nhiễu lớn hơn khi doanh thu nền lớn (D23, D25, D49).

### 6.6. Lấy mẫu

NUTS của PyMC. Profile mặc định: **4 chain × 1.000 warmup + 1.000 draws, target_accept 0,99**; profile nhanh 2 × 200 + 200, 0,9. `cores = min(chain, CPU)` khi `auto`; `compile_mode: NUMBA` cho máy không có g++. Seed = số thứ tự lần fit của dự án.

### 6.7. Chẩn đoán hội tụ (`diagnostics.evaluate`)

Từ `arviz.summary`: mỗi tham số đạt khi `R-hat < rhat_max` và `ESS bulk, ESS tail ≥ ess_min`. Tổng thể đạt khi cả ba: **R-hat lớn nhất < 1,01**, **ESS nhỏ nhất ≥ 400**, **số divergence ≤ 0** (ngưỡng mặc định; người dùng chỉnh trong Cài đặt). Bảng tham số sắp xếp từ ESS thấp nhất.

Fit `not_converged` vẫn xem được kết quả nếu người dùng **xác nhận chấp nhận** (`acknowledge-unreliable`); kết quả được gắn nhãn chưa đáng tin.

### 6.8. Cờ nhận diện yếu (`identification.py`) — chỉ cảnh báo, không sửa

Ngưỡng **đề xuất, chưa chốt** (`weak_identification` trong YAML):

| Cờ | Điều kiện |
|---|---|
| β gần 0 | trung vị β = ROI · tổng chi / (y_scale · Σ f) < 0,10 |
| K quá nhỏ | Hill: trung vị ec < 0,15 |
| λ chạm biên | Geometric: phân vị 97 của α > 0,95 |
| Gần như trùng prior | Độ co hẹp `1 − Var(posterior)/Var(prior)` < 0,10 (ROI dùng phương sai LogNormal giải tích) |

### 6.9. Tổng hợp posterior (`posterior.py`)

Draw của mọi chain được gộp (S mẫu); các tính toán nặng dùng tối đa **400 mẫu** (thinning đều).

- **HDI**: khoảng ngắn nhất chứa `prob` mẫu (mặc định 94 %).
- **ROI kênh**: mean, std, HDI, `P(ROI > 1)`.
- **mROI (ROI biên)**: tăng chi 1 % tại mức hiện tại: `ROI · (Σf(1,01·x) − Σf(x)) / (0,01 · Σf(x))`.
- **Tỷ trọng đóng góp** = ROI · tổng chi / tổng doanh thu thực tế × 100 %.
- **Dòng tổng** (`level = total`): tính **theo từng draw** (Σ ROI·chi / Σ chi) rồi mới lấy HDI — đúng hơn cộng cận các kênh.
- **Phân rã** (artifact `decomposition`): theo kỳ, giá trị trung bình posterior của nền (intercept + trend), mùa vụ, sự kiện, từng kênh (tiền tệ); dải dự báo posterior predictive (rút từ Student-t với seed 0, phân vị (1−p)/2 và 1−(1−p)/2); **độ phủ** = tỷ lệ kỳ doanh thu thật nằm trong dải; tổng cả cửa sổ của từng thành phần kèm HDI.
- **Đường phản hồi** (artifact `response_curve`): doanh thu tăng thêm trên cả cửa sổ khi nhân chi với hệ số **0; 0,1; …; 2,0**, `ROI · tổng chi · Σf(k·x) / Σf(x)`, mean và HDI 94 %.

Lưu kết quả: `model_metrics` (R-hat max, ESS min, divergence), `model_coefficients`, `model_roi`, `model_artifacts` (diagnostics, decomposition, response_curve — JSON trên kho tệp, kèm SHA-256), phiên bản thư viện (numpy, pandas, scipy, pymc, pytensor, arviz).

---

## 7. Bước 5 — Báo cáo

**Không tính lại gì**: mọi số đọc từ `model_roi` và các artifact. Fit phải ở trạng thái `ready`, hoặc `not_converged` đã được xác nhận.

| Phần | Nguồn / cách tính |
|---|---|
| Thông tin chung | Cửa sổ huấn luyện, bước thời gian, tiền tệ, công ty/ngành, HDI, cờ đáng tin |
| Tóm tắt | % doanh thu từ quảng cáo và ROI tổng, từ dòng `total` (`hdi_method = per_draw`); fit cũ không có dòng tổng thì cộng cận/bình quân theo chi (`sum_of_bounds`, rộng hơn thực) |
| Bảng ROI | ROI, mROI, % đóng góp, `P(ROI > 1)` từng kênh |
| Mức bằng chứng | **Không đủ** khi HDI của ROI chứa 1 **và** 0,1 < P(ROI>1) < 0,9; còn lại đủ |
| Khớp thực tế | Doanh thu thật, dự báo trung bình, dải dự báo, độ phủ |
| Phân rã | Cộng theo **tuần** (thứ Hai), thành phần: nền, mùa vụ, sự kiện, từng kênh; tổng kỳ chọn kèm HDI |
| Đường phản hồi | Đổi từ tổng cửa sổ sang **mỗi ngày** (chia số ngày); điểm hiện tại ở hệ số 1,0 |
| PDF | `report_pdf.render_report_pdf` gom các phần trên |

**Lọc theo giai đoạn** (`from`/`to`): phân rã và khớp thực tế lọc theo ngày. ROI, mROI, đường phản hồi chỉ có cho cả cửa sổ nên không đổi. % đóng góp và HDI của kỳ được **co giãn tỷ lệ** theo phần của kỳ trong tổng cửa sổ (`per_draw_scaled`) — là xấp xỉ.

`complete` cần có fit báo cáo được; bước `modeling` ở trạng thái `stale` vẫn cho hoàn tất vì báo cáo đọc fit cũ.

---

## 8. Bước 6 — Tối ưu ngân sách

Chạy trên **đường phản hồi đã lưu** của fit (không fit lại). Mỗi kênh là đường **tuyến tính từng khúc, đơn điệu** `chi/ngày → doanh thu/ngày` (mean, low, high), chỉ phủ **0 → 2 lần chi đã huấn luyện**: ngoài vùng này mô hình không có bằng chứng nên không phân bổ vượt.

### 8.1. Đầu vào

- Khoảng ngày [từ, đến] → `days`; mặc định 60 ngày ngay sau ngày cuối của dữ liệu.
- Tổng ngân sách > 0; ràng buộc min/max từng kênh.
- Mức nền/ngày = (Σ nền + Σ mùa vụ & sự kiện) / số ngày của cửa sổ huấn luyện.
- Phân bổ hiện tại = chi/ngày hiện tại × days.

### 8.2. Kiểm tra khả thi (`_bounds`)

Cận trên mỗi kênh = min(max người dùng, 2 × chi huấn luyện × days). Báo **không khả thi (422)** khi: min > max; min vượt vùng có bằng chứng; Σ min > ngân sách; Σ max < ngân sách.

### 8.3. Thuật toán phân bổ (`allocate`)

1. **Tham lam (greedy)**: bắt đầu từ mức min; chia phần còn lại thành bước = ngân sách / 600 (≥ 1); mỗi bước cấp cho kênh có **lợi biên lớn nhất** `(R(x+Δ) − R(x)) / Δ` còn chỗ.
2. **Ứng viên thứ hai**: phân bổ hiện tại co giãn về đúng ngân sách, sửa cho nằm trong cận (`_repair`: kẹp vào cận rồi rải phần chênh theo tỷ lệ chỗ trống).
3. **Cải thiện bằng chuyển tiền giữa cặp kênh** (`_improve`) cho từng ứng viên: thử chuyển một bước từ kênh A sang kênh B, nhận nếu tổng doanh thu kỳ vọng tăng; bước bắt đầu = ngân sách/20, chia đôi khi không cải thiện được, dừng khi < ngân sách/20.000 (≥ 1) hoặc 5.000 vòng. Bước này thoát được chỗ kẹt của greedy trên đường hình chữ S (phẳng ở chi thấp).
4. Chọn ứng viên có doanh thu kỳ vọng cao nhất → **đề xuất không bao giờ kém phân bổ hiện tại co giãn**.
5. Làm tròn số nguyên; phần lệch làm tròn dồn vào kênh còn nhiều chỗ nhất để tổng vẫn đúng ngân sách.

### 8.4. Bất định và so sánh (`expected`, `compare`)

- Độ lệch chuẩn tương đối mỗi kênh tại x = (high − low) / (2z · mean), z từ xác suất HDI (94 % → z ≈ 1,881).
- Doanh thu kỳ vọng = nền × days (không có dải) + Σ phản hồi kênh; sd tổng = √Σ(giá trị × sd tương đối)² — giả định **các kênh độc lập**, bỏ qua bất định của nền (xấp xỉ, ghi trong docstring).
- Chênh lệch đề xuất − hiện tại: mean, dải ± z·sd, % so với hiện tại; chênh < 1e-5 doanh thu nền coi như 0.
- **P(đề xuất tốt hơn)** = Φ(mean / sd), kẹp trong [0,01; 0,99].
- mROI tại mức đề xuất = độ dốc đoạn đường cong; dải HDI lấy dải mROI của fit nhân theo tỷ lệ.
- Ghi chú từng kênh: chạm giới hạn vùng có bằng chứng, chạm ngưỡng min/max, kênh “không đủ bằng chứng → nên giữ gần mức hiện tại”.

### 8.5. Mô phỏng và kịch bản

- `simulate`: người dùng nhập số tiền từng kênh → doanh thu kỳ vọng, chênh lệch, P(tốt hơn), mROI.
- Kịch bản lưu trong `budget_scenarios` (JSON); khi lưu, tổng phân bổ phải khớp ngân sách (sai ≤ 1 đơn vị tiền).
- Sự kiện tương lai chỉ ghi để tham khảo: mô hình không có hiệu ứng riêng cho kỳ mới nên không đổi số.
- Bước 6 `done` khi người dùng tính được một phân bổ đề xuất.

---

## 9. Khu quản trị (`/admin`, `src/api/admin`, `src/services/admin`)

Chỉ tài khoản admin (`scripts/make_admin.py`). Mỗi module có router/service/repository riêng và khai báo phía web trong `webapp/src/pages/admin/modules.js`.

| Module | Chức năng |
|---|---|
| Tổng quan | Số người dùng, prior, hàm đang bật, hàng đợi fit |
| Người dùng | Tìm, lọc, cấp/rút quyền admin, khóa/mở |
| Prior | Phân loại prior, danh mục prior (phân phối + tham số, xem trước), **nhập CSV prior học được** (kiểm tra cột, số hữu hạn, `sd_log > 0`, không lặp ô) |
| Hàm biến đổi | Bật/tắt, đặt mặc định, nhãn, prior cho từng tham số; chỉ liệt kê được hàm có trong **registry** của engine |
| Lấy mẫu | Bộ cấu hình sampler (chuẩn, nhanh, tự đặt) |
| Nhật ký | Ai sửa gì, giá trị trước/sau |

Thêm hàm adstock/bão hòa mới: code công thức trong `transforms.py` + `model.py`, đăng ký trong `registry.py`, rồi admin thêm vào danh mục và bật. Thay đổi danh mục **chỉ áp dụng cho lần fit mới** (spec đã chụp).

---

## 10. Lưu trữ tệp, nhật ký, tổng quan

- **Kho tệp** (`file_storage.py`, `FILE_STORAGE = local | r2 | s3`): DB chỉ giữ metadata và `storage_key`; khóa chứa `..`, bắt đầu bằng `/` hoặc có `\` bị từ chối; bucket riêng tư, tệp chỉ đi qua backend. Đọc bằng `read_bytes` hoặc `open_local` (tải về tệp tạm khi ở R2/S3). Chuyển kho: `scripts/migrate_storage.py` (chạy thử, rồi `--apply`). Chi tiết: `docs/system/storage.md`.
- **Xóa dự án**: một transaction xóa dự án cùng các lần fit và phiên bản dữ liệu; tệp trên kho xóa sau khi commit.
- **Đổi ánh xạ / đổi tệp**: xóa các bản sửa của Bước 2 (`reset_project_quality`), nhưng giữ lại phiên bản dữ liệu mà một lần fit đã huấn luyện trên đó (`drop_project_versions`).
- **Nhật ký hoạt động** (`activity_log`): mọi quyết định (lưu ánh xạ, sửa/hoàn tác dữ liệu, quyết định đổi chế độ, bắt đầu/kết thúc fit, xuất báo cáo, tối ưu, kịch bản). Lỗi ghi nhật ký không làm hỏng kết quả fit.
- **Tổng quan/Dashboard**: dự án có bước `stale` hoặc fit `not_converged` được đánh dấu cần chú ý.

---

## 11. Học prior ROI offline (nghiên cứu, `research/prior_learning`)

Chạy **tách hẳn khỏi backend**; sản phẩm duy nhất đưa vào app là tệp `learned_priors_export.csv` (ngành × kênh → median, HDI, `mu_log`, `sd_log`, số công ty), nhập qua admin hoặc đặt ở `configs/priors/`. Chi tiết đầy đủ: `docs/model/prior-learning.md`.

- **Dữ liệu**: 28 công ty, 3 ngành (Apparel 12, Home & Garden 9, Beauty & Fitness 7), 5 loại tiền; mỗi chuỗi chia train/val/test theo thời gian (test = 180 ngày cuối).
- **Giai đoạn 1**: fit **riêng từng công ty** trên tập train bằng mô hình tự dựng (cùng họ với engine của app: geometric L=28, Hill tự do, Fourier năm 3/tuần 2, trend nút 120 ngày neo nút đầu, Student-t σ tỷ lệ mức nền). Bỏ kênh < 0,1 % chi trước khi fit.
- **Loại prior giai đoạn 1** khỏi dữ liệu: likelihood xấp xỉ `L_kc(θ) ∝ p_post(θ) / p_prior(θ)` trên log ROI, mỗi mật độ ước bằng hỗn hợp Gauss (GMM) từ mẫu; chỉ kẹp `log p_prior` ngoài phân vị 0,5–99,5 % của posterior; đưa vào giai đoạn 2 bằng `pm.Potential`. Loại cặp chi < 1 % tổng chi công ty (D48).
- **Giai đoạn 2 — mô hình phân loại chéo** trên log ROI của cặp công ty × kênh:
  `θ_kc = μ0 + α[ngành] + γ[kênh] + δ[ngành, kênh] + u[công ty] + b·x_kc + σ·e_kc`, với x = log tỷ trọng chi (trừ tâm), tham số hóa không tâm; NUTS 4 × (1.000 + 2.000), target_accept 0,99.
- **Prior cho công ty mới** ngành v, kênh c: phân phối dự báo của một công ty mới (gồm τ_công ty và σ), tại x_ref = trung vị tỷ trọng chi của kênh; lấy median và HDI 94 % của exp(log ROI).
- **Đánh giá**: leave-one-company-out (độ hiệu chỉnh của prior), dự báo trên tập test, so sánh với 4 đối chứng (`reports/final_comparison/`), biến thể gộp `structure_pooled` (commit `10bc0ba`, `aa2211f`).
- **Phạm vi áp dụng**: chỉ đúng với dự án dùng doanh thu thuần = giá gốc − giảm giá.

---

## 12. Mã chưa dùng trong luồng web

- `src/pipeline/ingestion/` (readers, mapping 4 lớp, normalization, validation, DQC, feature_engineering, aggregation/VIF): pipeline ingestion cũ, hiện chỉ dùng bởi script nghiên cứu (`scripts/ingest_split.py`, `scripts/run_pipeline_on_*.py`). Luồng web dùng `csv_inspect` + `quality_frame` thay thế.
- Các tệp rỗng giữ chỗ (`orchestrator.py`, `pipeline/preprocessing/*`, `pipeline/reporting/*`, phần rỗng của `optimization/` và `modeling/`, `src/config.py`, `src/constants.py`, `docs/architecture.md`, `docs/pipeline.md`, `docs/user-guide.md`) đã xóa ngày 26/11/2026. Logic thật nằm ở `services/`, `pipeline/modeling/` và `pipeline/optimization/budget_allocation.py`.

---

## 13. Bảng hằng số và cấu hình

| Hằng số | Giá trị | Vị trí |
|---|---|---|
| Kích thước tệp tối đa | 50 MB | `csv_inspect.MAX_BYTES` |
| Độ dài chuỗi khuyến nghị | 365 ngày | `quality_frame.MIN_LENGTH_DAYS` |
| Cửa sổ ngoại lai | ±14 kỳ, ≥ 10 giá trị, IQR k = 3 | `quality_frame` |
| Ngưỡng ngày gai | +45 %, cửa sổ ±14, chi cao ≥ 2,5× TB 28 kỳ | `features_frame` |
| Ngưỡng đổi chế độ | 25 %, w = 6–26, tối đa 3 | `features_frame` |
| Lag tối đa mặc định / giới hạn | 28 / 1–60 | `features_frame` |
| Prior ROI mặc định | median 2,0, HDI 1,2–3,1 (z = 1,881) | `features_frame.DEFAULT_ROI_PRIOR` |
| Tỷ trọng chi tối thiểu dùng prior học được | 1 % | `model_config.yaml › priors` |
| Loại kênh khỏi fit | < 0,1 % tổng chi | `model_config.yaml › engine` |
| Số kỳ tối thiểu để fit | 20 | `design.MIN_PERIODS` |
| Khoảng nút trend | 120 ngày | `design.TREND_NODE_DAYS` |
| Sampler chuẩn / nhanh | 4×(1000+1000), 0,99 / 2×(200+200), 0,9 | `model_config.yaml` |
| Ngưỡng chẩn đoán | R-hat < 1,01, ESS ≥ 400, divergence ≤ 0 | Cài đặt (mặc định trong `pymc_engine`) |
| Heartbeat / job chết | 30 s / 300 s | `configs/worker.yaml` |
| Mẫu tối đa cho đường cong | 400 | `posterior.MAX_DRAWS_FOR_CURVES` |
| Đường phản hồi | hệ số 0–2,0, bước 0,1 | `posterior.CURVE_MULTIPLIERS` |
| Ngưỡng “không đủ bằng chứng” | HDI chứa 1 và 0,1 < P(ROI>1) < 0,9 | `report_service.PROB_SUFFICIENT` |
| Bước greedy / cải thiện | ngân sách/600; ngân sách/20 → /20.000, ≤ 5.000 vòng | `budget_allocation` |
| Kỳ tối ưu gợi ý | 60 ngày | `optimize_service.SUGGESTED_DAYS` |
| Mật khẩu | 12–128 ký tự, PBKDF2-SHA256 600.000 vòng | `auth_service`, `database/security.py` |
| Phiên | 8 giờ, cookie `mmm_session` | `api/app.py` |
