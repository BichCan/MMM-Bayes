# Mô tả chức năng giao diện MMM Bayes (cho ghép API)

Oct 30, 2026 · @bicc

## Quy ước chung

Mỗi trang dưới đây ghi: mục đích, các khối hiển thị kèm API cấp dữ liệu, hành động của người dùng kèm API ghi, và quy tắc / trạng thái cần xử lý khi code. Tên endpoint khớp thuộc tính `data-api` trong mã thiết kế (canvas "Giao diện MMM Bayes"); đây là tên gợi ý, có thể đổi khi làm backend.

**Thành phần dùng chung**

| Thành phần | Tham số | Dữ liệu cần | API |
| --- | --- | --- | --- |
| Sidebar (`Nav`) | `mode`: global / project · `active`: trang hoặc bước đang mở | Tên dự án, tên DN, ngành › ngành phụ; trạng thái worker nền | `GET /api/projects/{id}` · `GET /api/workers/status` |
| Topbar | `crumbs` (breadcrumb) · `status`: none / draft / processing / warning / completed / error | Trạng thái dự án, tài khoản | `GET /api/auth/me` |
| Hồ sơ doanh nghiệp (`Profile`) | `state`: dirty / saved / unknown | Tên DN, ngành, ngành phụ, tiền tệ; danh mục ngành đã học | `GET/PUT /api/projects/{id}/company-profile` · `GET /api/hierarchy/catalog` |

**Dạng dữ liệu kết quả**: mọi con số kết quả (ROI, ROI biên, đóng góp, doanh thu dự kiến) trả về `{mean, hdi_low, hdi_high}`; ROI kèm `p_gt_1` (xác suất ROI > 1) và `evidence`: `sufficient` | `insufficient`. Giao diện không được hiện một con số kết quả nào thiếu HDI 94%.

**Trạng thái dự án** (Topbar, bảng Dự án): Nháp · Đang xử lý · Cần xem cảnh báo · Hoàn tất · Lỗi. Trạng thái lần fit: Đang chạy · Đã dừng · Lỗi · Hoàn tất.

**Bốn trạng thái mỗi vùng gọi API**: đang tải (khung xám đúng kích thước), trống (một câu + một nút), lỗi (nguyên văn lỗi + "Thử lại"), có dữ liệu. Xem artboard "Bảng trạng thái".

**Nguyên tắc**: hệ thống không tự sửa dữ liệu — mọi sửa đổi do người dùng bấm, được ghi vào `quality/actions` và hoàn tác được; tệp gốc giữ nguyên. Chỉ thao tác xóa mới dùng hộp thoại xác nhận.

## Tài khoản

### Đăng nhập (`Login`)

Người dùng đăng nhập bằng email + mật khẩu hoặc Google; thành công thì chuyển tới Tổng quan.

| Hành động | API | Kết quả |
| --- | --- | --- |
| Tiếp tục với Google | `GET /api/auth/google/start` → `GET /api/auth/google/callback` | Tạo phiên; email đã có tài khoản mật khẩu → màn liên kết |
| Đăng nhập | `POST /api/auth/login` {email, password, remember} | 200 → Tổng quan · 401 → báo sai, đếm số lần thử còn lại · 423 → tạm khóa 15 phút |
| Quên mật khẩu | `POST /api/auth/password-reset` {email} → `POST /api/auth/password-reset/confirm` {token, password} | Liên kết có hiệu lực 30 phút |

### Đăng ký (`Register`)

| Hành động | API | Kết quả |
| --- | --- | --- |
| Đăng ký bằng Google | như đăng nhập Google | Tạo tài khoản, bỏ qua xác minh email |
| Tạo tài khoản | `POST /api/auth/register` {name, email, password, accept\_terms} | Gửi email xác minh → màn "Kiểm tra hộp thư" |
| Gửi lại email | `POST /api/auth/verify-email/resend` | Chờ 60 giây giữa hai lần |
| Bấm liên kết trong email | `POST /api/auth/verify-email` {token} | Kích hoạt tài khoản |

Quy tắc mật khẩu kiểm tra ngay khi gõ (phía client) và lại ở server: ≥ 8 ký tự, có chữ hoa và thường, có chữ số.

### Trạng thái (`AuthStates`)

Sai mật khẩu, quên mật khẩu, chờ xác minh email, liên kết Google khi email trùng (`POST /api/auth/google/link` {password}). Tất cả hiện trong khung form, không popup. Phiên đăng nhập: `GET /api/auth/me` khi tải app, `POST /api/auth/logout` ở menu tài khoản.

## Ngoài dự án

Sidebar chế độ `global`. Năm trang, không phụ thuộc dự án nào.

### Tổng quan (`Main`)

| Khối | Hiển thị | API |
| --- | --- | --- |
| 4 thẻ KPI | Số dự án theo trạng thái; dự án có kết quả đáng tin; lần fit đang chạy (link tới Theo dõi fit); số việc cần xử lý | `GET /api/overview` |
| Dự án gần đây | 5 dự án mới cập nhật: tên, DN, bước hiện tại, trạng thái | `GET /api/projects?sort=updated&limit=5` |
| Nhật ký hoạt động | 5–6 thao tác mới nhất | `GET /api/activity?limit=6` |

Bấm tên dự án mở đúng bước đang dở (backend trả `current_step`).

### Dự án (`Projects`)

| Hành động | API |
| --- | --- |
| Tạo dự án (tên, mô tả) | `POST /api/projects` → mở Bước 1 |
| Tìm, lọc theo trạng thái và bước | `GET /api/projects?q=&status=&step=` |
| Mở dự án | điều hướng tới `current_step` |
| Xóa | hộp thoại gõ tên dự án → `DELETE /api/projects/{id}` |

Cột bảng: tên, doanh nghiệp, ngành › ngành phụ, bước hiện tại (kèm thanh x/6), trạng thái, cập nhật.

### Tệp dữ liệu (`Files`)

| Hành động | API | Quy tắc |
| --- | --- | --- |
| Tải CSV | `POST /api/files` (multipart) | Đọc thử ngay; lỗi đọc hiện nguyên văn |
| Danh sách, lọc theo dự án | `GET /api/files?project=&q=` | Hiện kích thước, số hàng × cột, khoảng ngày, dự án đang dùng |
| Tải xuống | `GET /api/files/{id}/download` |  |
| Xóa | `DELETE /api/files/{id}` | Không xóa được tệp đang được dự án dùng (409) |

### Hoạt động (`Activity`)

Nhật ký mọi quyết định, dùng làm bằng chứng cho khóa luận. `GET /api/activity?type=&project=&from=&to=`, nhóm theo ngày. Loại: Dữ liệu, Quyết định, Fit, Xuất. Xuất CSV: `GET /api/activity/export.csv`. Mọi API ghi ở các trang khác nên tự ghi một dòng hoạt động ở backend.

### Cài đặt (`Settings`)

`GET/PUT /api/settings/account` (tên, email) · `GET/PUT /api/settings/system` (thư mục dữ liệu chỉ đọc, số lần fit song song, thông báo trình duyệt, định dạng số) · `GET /api/settings/model-defaults` (ngưỡng chẩn đoán, chỉ đọc) · Xóa toàn bộ dữ liệu: hộp thoại xác nhận → `DELETE /api/data`.

## Bước 1 · Hồ sơ, tải dữ liệu & ánh xạ (`Upload`)

Mỗi dự án là dữ liệu theo ngày của một doanh nghiệp. Trang gồm panel Hồ sơ bên trái và vùng tải tệp, ánh xạ, gộp nhóm bên phải.

**Hồ sơ doanh nghiệp**

| Trường | Bắt buộc | Nguồn / quy tắc |
| --- | --- | --- |
| Tên doanh nghiệp | Có | Nhập tay |
| Ngành, ngành phụ | Có | Chọn từ `GET /api/hierarchy/catalog`; chọn "Khác" thì hiện ô tên ngành phụ mới, lưu vào danh mục |
| Tiền tệ | Có | VND, USD…; dùng chung cho doanh thu và chi tiêu |

Lưu: `PUT /api/projects/{id}/company-profile`. Phản hồi cần `prior_source`: `subindustry` (kèm số DN đã học, phiên bản mô hình) hoặc `industry_only` (ngành phụ mới, chưa có prior). Chưa lưu hồ sơ thì không sang bước 2.

**Tải tệp và ánh xạ cột**

| Hành động | API | Quy tắc |
| --- | --- | --- |
| Chọn tệp có sẵn / tải tệp mới | `GET /api/files` · `POST /api/projects/{id}/datasets` | Trả encoding, dấu phân cách, số hàng, danh sách cột |
| Lấy cột + giá trị mẫu + kiểu | `GET /api/datasets/{id}/columns` |  |
| Gán vai trò → cột | `PUT /api/datasets/{id}/mapping` | Bắt buộc: ngày, giá gốc, giảm giá, ≥ 1 kênh. Tùy chọn: tiền tệ. Thiếu bắt buộc → 400 kèm tên vai trò |
| Thêm kênh chi tiêu | thêm dòng vào mapping | Người dùng tự đặt tên kênh |
| Thành phần khả dụng | `GET /api/datasets/{id}/components` | Vai trò thiếu → thành phần tắt kèm lý do, không điền giá trị giả |
| Cột không dùng | `GET /api/datasets/{id}/columns?unmapped=true` | Bỏ qua khi fit |

Doanh thu mục tiêu = giá gốc − giảm giá, tính ở backend.

**Gộp nhóm kênh** (không bắt buộc)

| Hành động | API |
| --- | --- |
| Tạo nhóm: tên, tên cột gộp (tự sinh, sửa được), ≥ 2 kênh | `POST /api/datasets/{id}/channel-groups` |
| Áp dụng / bỏ nháp | `PUT …/channel-groups/{gid}` {status: applied} · `DELETE …/{gid}` |

Cột gộp = tổng chi tiêu các kênh con theo ngày, tính sau khi xử lý giá trị thiếu ở bước 2. Một kênh chỉ thuộc một nhóm. Sau khi gộp, mọi màn sau chỉ thấy kênh gộp.

Nút "Lưu & kiểm tra chất lượng": lưu mapping rồi chạy `POST /api/projects/{id}/quality/run`, chuyển sang Bước 2.

## Bước 2 · Chất lượng dữ liệu (`Quality`, `DataEditor`)

Hệ thống phát hiện, người dùng sửa. Mọi sửa đổi ghi vào bản đã xử lý (tệp gốc giữ nguyên) và hoàn tác được. Toàn bộ kết quả kiểm tra: `GET /api/projects/{id}/quality`.

| Khối | Chặn fit? | Nội dung | API đọc | Hành động → API ghi |
| --- | --- | --- | --- | --- |
| Lỗi cấu trúc | Có | Mỗi lỗi một dòng: ngày trùng, chi tiêu âm (loại, vị trí, gợi ý) | `GET …/quality/structural` | Cộng gộp · Xóa giữ dòng đầu · Đặt về 0 → `POST …/quality/actions` · "Sửa" mở popup tại dòng lỗi |
| Cảnh báo độ tin cậy | Không | 5 ô: độ dài, kênh dùng được, liên tục theo ngày, doanh thu ≤ 0, tiền tệ | `GET …/quality/reliability` | "Sửa trong bảng" mở popup |
| Giá trị thiếu | Không (ngày thiếu phải điền trước khi fit) | Bảng theo cột: số ô, tỷ lệ, khoảng dài nhất, gợi ý | `GET …/quality/missing` | Chọn cột → Điền 0 / trung bình / trung vị / nội suy / giữ trống / xóa dòng; xem trước rồi Áp dụng → `POST …/quality/actions` |
| Ngoại lai | Không | Ngày, cột, giá trị, mức thường, bội số, gợi ý | `GET …/quality/outliers?method=&k=` | Giữ / thay trung vị / cắt về ngưỡng / xóa dòng → `POST …/quality/actions` |
| Lịch sử xử lý | — | Mỗi thao tác một dòng | `GET …/quality/actions` | Hoàn tác → `POST …/quality/actions/{aid}/undo` |

**Ngưỡng cảnh báo độ tin cậy** (backend trả giá trị thực tế + ngưỡng + đạt/không)

- Độ dài chuỗi ≥ 635 ngày.
- ≥ 2 kênh dùng được; kênh dùng được khi chi > 0 ở ≥ 50% số ngày.
- Liên tục theo ngày.
- Doanh thu ≤ 0: có cột giảm giá thì cho phép ≤ 5% số ngày; không có thì mọi ngày ≤ 0 đều cảnh báo.
- Tiền tệ: chỉ kiểm tra khi tệp có cột tiền tệ, so với tiền tệ trong hồ sơ.

**Body của `POST …/quality/actions`**: `{type: fill_zero | fill_mean | fill_median | interpolate | keep | delete_rows | merge_duplicates | keep_first | set_value | clip, columns?, rows?, value?}`. Trả về số ô / dòng bị đổi để hiện dòng xem trước (nên có `dry_run: true`).

**Popup sửa thủ công (`DataEditor`)** — popup duy nhất ngoài hộp thoại xóa.

| Hành động | API |
| --- | --- |
| Tải dòng theo bộ lọc (có vấn đề / thiếu / ngoại lai / tất cả), tìm ngày, phân trang | `GET /api/projects/{id}/data?only_issues=&q=&page=` |
| Mở từ nút "Sửa" của một lỗi | thêm `focus=<row id>` để cuộn tới và tô dòng |
| Sửa một ô; chọn nhiều dòng + hành động nhanh | giữ ở client, "Lưu thay đổi" → `PATCH /api/projects/{id}/data/cells` \[{row, col, value}\] |

Nút "Tiếp tục" bị khóa khi còn lỗi cấu trúc. Biến động doanh thu (ngày gai, đổi chế độ) không xử lý ở đây.

## Bước 3 · Tạo đặc trưng (`Features`)

Ba phần theo thứ tự; chỉ khóa nút tiếp tục khi còn ngày gai chưa quyết định.

**1 · Biến động doanh thu** — `GET /api/projects/{id}/revenue-anomalies` trả `{series, regimes[], spikes[]}` (phát hiện trước khi fit, không dùng mô hình).

| Mục | Hiển thị | Người dùng chọn | API ghi | Chặn? |
| --- | --- | --- | --- | --- |
| Đổi chế độ (thẻ riêng) | Ngày bắt đầu, % so cùng kỳ, chi tiêu QC so cùng kỳ | Giữ nguyên / Đánh dấu đổi chế độ (+ ngày bắt đầu, lý do, ghi chú) | `PUT …/revenue-anomalies/{aid}` {decision: keep \| regime\_shift, start\_date, reason, note} | Không |
| Ngày gai (bảng) | Ngày, mức tăng so nền, chi tiêu QC (× TB 28 ngày), cảnh báo QC cao | Gán sự kiện (khuyến mãi / ra mắt sản phẩm / khác + tên) hoặc Bỏ qua | `PUT …/revenue-anomalies/{aid}` {decision: event \| ignore, event\_type, name} | Có, khi còn "chưa quyết định" |

Chỉ ngày gai được gán sự kiện mới thành biến sự kiện. Cảnh báo "đừng gán chỉ vì doanh thu cao" luôn hiện.

**2 · Sự kiện lịch** — lặp lại hằng năm.

| Hành động | API |
| --- | --- |
| Danh sách (mặc định + người dùng thêm), bật/tắt | `GET /api/projects/{id}/calendar-events` · `PUT …/{eid}` {enabled} |
| Thêm / sửa | `POST` / `PUT …/calendar-events` {name, rule} |
| Khôi phục sự kiện mặc định | `POST …/calendar-events/{eid}/reset` |
| Xóa (chỉ sự kiện tự thêm) | `DELETE …/calendar-events/{eid}` |
| Xem trước các ngày rơi vào từng năm | `POST …/calendar-events/preview` {rule} |

`rule` có 3 dạng: `{type: fixed, day, month}` · `{type: nth_weekday, weekday, nth (1–5 | last), month, offset_days, duration_days}` · `{type: lunar, day, month, duration_days}`. Mặc định: Black Friday = Thứ Năm thứ 4 tháng 11 + 1 ngày; Cuối tuần Thanksgiving–Cyber Monday = Thứ Năm thứ 4 + 0, 2, 3, 4 ngày.

**3 · Adstock, bão hòa, prior ROI** — `GET/PUT /api/projects/{id}/channel-transforms`, mỗi kênh: `{adstock: geometric | weibull, max_lag, saturation: hill | logistic, roi_prior}`.

- `roi_prior.source`: `hierarchical` (mặc định, lấy từ ngành phụ) hoặc `manual` {median, hdi\_low, hdi\_high}; backend đổi sang LogNormal.
- Xem trước phân phối prior: `POST …/channel-transforms/prior-preview`.
- "Khôi phục mặc định": `POST …/channel-transforms/reset`.

Sự kiện tương lai không khai báo ở đây mà ở Bước 6.

## Bước 4 · Huấn luyện mô hình (`ModelConfirm`, `ModelFit`, `ModelDiag`)

Fit chạy trong **worker nền ở backend**, không chạy trong trình duyệt: đóng tab, tải lại trang hay tắt máy trình duyệt đều không dừng fit, miễn tiến trình backend còn chạy. Ba tab trong cùng một trang.

### 4a · Xác nhận cấu hình

| Khối | API |
| --- | --- |
| Thành phần mô hình (trend, mùa vụ, sự kiện đã gán, adstock/bão hòa từng kênh, nhiễu Student-t, đổi chế độ, thành phần bị tắt kèm lý do) | `GET /api/projects/{id}/model-config` |
| Nguồn prior phân cấp (ngành → ngành phụ → DN, phiên bản mô hình nền) | nằm trong `model-config` |
| Thời gian ước tính | `GET /api/fits/estimate?project={id}` |
| Cài đặt sampler (nâng cao, chỉ đọc) | nằm trong `model-config` |

Nút "Đi nhanh tới" chỉ là link tới Bước 1/2/3. Nút **"Bắt đầu fit"** chỉ bật khi đã tick "Tôi đã xem cấu hình" → `POST /api/projects/{id}/fits` {config\_hash} → trả `{fit_id, job_id}` ngay (202), không chờ fit xong. Đây là đường duy nhất khởi động fit.

### 4b · Theo dõi fit — cơ chế worker

1. Backend nhận `POST …/fits`, lưu job vào DB với trạng thái `queued`, đẩy vào hàng đợi, trả `job_id`.
2. Worker (tiến trình riêng, ví dụ Celery/RQ hoặc process pool) lấy job, đổi sang `running`, ghi tiến độ vào DB theo từng giai đoạn: chuẩn bị dữ liệu → khởi động sampler → lấy mẫu → tính kết quả → chẩn đoán.
3. Trình duyệt chỉ **đọc** trạng thái: mở SSE `GET /api/jobs/{job_id}/events`; mất kết nối thì fallback poll `GET /api/jobs/{job_id}` mỗi 3–5 giây.
4. Mở lại tab: gọi `GET /api/projects/{id}/jobs?status=running` để lấy job đang chạy rồi nối lại bước 3. Sidebar và Tổng quan dùng `GET /api/workers/status`.
5. Xong hoặc lỗi: worker ghi `succeeded` / `failed`; trình duyệt nhận sự kiện cuối, bật thông báo trình duyệt nếu người dùng bật, chuyển sang tab Chẩn đoán.
6. Khởi động lại backend khi đang fit: job `running` không còn worker được đánh `failed` với lỗi "backend bị tắt giữa chừng" (không tự chạy lại).

**Dữ liệu job** (`GET /api/jobs/{job_id}` và mỗi sự kiện SSE): `{job_id, fit_id, status: queued | running | stopping | stopped | succeeded | failed, progress: 0–100, stage, stages[{name, status, elapsed}], started_at, elapsed_s, eta_s, divergences_so_far, error?}`.

| Hành động | API | Kết quả trên màn |
| --- | --- | --- |
| Dừng fit | `POST /api/jobs/{job_id}/cancel` | `stopping` → `stopped`; cùng màn, thẻ "Đã dừng" + thanh xám; không tạo kết quả dở dang; nút Chỉnh cấu hình / Fit lại |
| Xem lỗi | `GET /api/jobs/{job_id}/error` → `{category: data \| features \| sampler \| unknown, step, target, message, raw}` | Thẻ nguyên nhân + nút đi tới bước cần sửa; `raw` hiện nguyên văn |
| Lịch sử các lần fit | `GET /api/projects/{id}/fits` | Bảng lần, bắt đầu, thời lượng, kết quả |

Mỗi dự án chỉ một job chạy cùng lúc (409 nếu bấm fit khi đang chạy). Số job song song toàn hệ thống theo Cài đặt; vượt thì xếp hàng `queued`.

### 4c · Chẩn đoán

`GET /api/fits/{fit_id}/diagnostics` trả: tóm tắt đạt/không, R-hat lớn nhất, ESS nhỏ nhất, số divergence (ngưỡng: R-hat < 1,01; ESS ≥ 400; 0 divergence), và bảng hội tụ theo tham số {name, rhat, ess\_bulk, ess\_tail, passed}. Đạt → mở khóa Bước 5. Không đạt → kết quả bị khóa, có nút "Vẫn xem, gắn nhãn chưa đáng tin" → `POST /api/fits/{fit_id}/acknowledge-unreliable`. Đánh giá ngoài mẫu và placebo chưa hiển thị trên giao diện.

## Bước 5 · Báo cáo (`Report`, `Compare`)

Chỉ mở khi lần fit chọn có chẩn đoán đạt (hoặc đã xác nhận "vẫn xem" — khi đó mọi khối gắn nhãn chưa đáng tin). Hai tab trong trang. Bộ lọc giai đoạn truyền `?from=&to=` cho mọi API.

### 5a · Kết quả doanh nghiệp

| Khối | API | Dữ liệu cần |
| --- | --- | --- |
| 3 thẻ tóm tắt | `GET /api/fits/{id}/summary` | % doanh thu do QC, ROI tổng, số kênh không đủ bằng chứng — đều kèm HDI |
| Doanh thu thật so với dự đoán | `GET /api/fits/{id}/fit-vs-actual` | Mỗi ngày: actual, pred\_mean, pred\_low, pred\_high; tỷ lệ ngày nằm trong HDI |
| Phân rã doanh thu | `GET /api/fits/{id}/decomposition?freq=week` | Mỗi tuần: base, seasonality, events, từng kênh (mean + HDI cho chế độ bảng); tổng khớp đường dự đoán |
| ROI theo kênh | `GET /api/fits/{id}/roi` | Mỗi kênh: roi {mean, hdi\_low, hdi\_high}, p\_gt\_1, contribution\_pct {mean, hdi}, evidence |
| ROI trung bình so với ROI biên | `roi` + `response-curves` | Mỗi kênh: roi và mroi, đều kèm HDI |
| Đường phản hồi | `GET /api/fits/{id}/response-curves` | Mỗi kênh: mảng {spend, mean, low, high}, current\_spend, current\_response, mroi {mean, hdi} — client vẽ đường từ gốc (độ dốc ROI) và tiếp tuyến (độ dốc ROI biên) |
| Xuất báo cáo | `GET /api/fits/{id}/report?format=pdf` |  |

Quy tắc hiển thị: `evidence = insufficient` → nhãn "? Không đủ bằng chứng", thanh sọc, chấm rỗng, màu trung tính, không dùng màu lỗi. Tooltip ROI diễn giải bằng lời từ cùng dữ liệu, không cần API riêng.

### 5b · So sánh trong ngành

`GET /api/fits/{id}/peer-comparison?channel=&metric=roi|contribution_pct` trả cho ngành, ngành phụ và doanh nghiệp: {mean, hdi\_low, hdi\_high}, khoảng 10–90% các DN tham chiếu, số DN tham chiếu, `p_above_subindustry`. Bảng mọi kênh: `GET /api/fits/{id}/peer-comparison/channels`. DN tham chiếu ẩn danh; chỉ so thước đo tương đối, không so số tiền tuyệt đối. Ngành phụ mới (chưa có prior) thì chỉ so với ngành.

## Bước 6 · Tối ưu ngân sách (`Optimize`)

Cột trái là form tham số, vùng phải là kết quả và bảng chỉnh tay.

**Form tham số**

| Trường | Quy tắc |
| --- | --- |
| Tổng ngân sách, từ ngày – đến ngày | Bắt buộc |
| Sự kiện trong khoảng | Danh sách từ `GET /api/projects/{id}/future-events?from=&to=` + sự kiện lịch rơi vào khoảng; thêm mới `POST …/future-events` {name, type, from, to} |
| Ràng buộc min / max từng kênh | Tổng min > ngân sách → báo không khả thi ngay tại form, không tự sửa |

"Tính phân bổ đề xuất" → `POST /api/fits/{id}/optimize` {budget, from, to, events\[\], constraints\[{channel, min, max}\]}. Lỗi 422 `infeasible` kèm lý do. Nếu tính lâu có thể chạy qua cùng cơ chế job ở Bước 4.

**Kết quả trả về**: doanh thu dự kiến theo phân bổ hiện tại và đề xuất {mean, hdi}; chênh lệch {mean, hdi} + p\_better (tính trên cùng mẫu posterior); mỗi kênh: current, proposed, mroi\_at\_proposed {mean, hdi}, evidence, note (ví dụ chạm ngưỡng max).

**Bảng chi tiết và chỉnh tay**

| Cột / thành phần | Nguồn |
| --- | --- |
| Hiện tại, Đề xuất, ROI biên | kết quả `optimize` |
| Chỉnh tay | Nhập ở client |
| Đề xuất so với hiện tại | Client tính: (chỉnh tay hoặc đề xuất) − hiện tại, hiện số tiền và % |
| Dòng Tổng | Client cộng 3 cột, so với ngân sách: khớp / vượt / dư |
| Kênh không đủ bằng chứng | `evidence = insufficient` → nhãn + cảnh báo ở cột Ghi chú, thanh sọc |

| Hành động | API |
| --- | --- |
| Cân lại theo ngân sách (trừ phần chênh theo tỷ lệ ở kênh chưa chỉnh) | client tính |
| Tính lại kết quả dự kiến (bị khóa khi tổng không khớp) | `POST /api/fits/{id}/simulate` {allocation\[\], from, to, events\[\]} → doanh thu dự kiến + HDI, ROI biên từng kênh |
| Lưu kịch bản | `POST /api/projects/{id}/scenarios` · danh sách `GET …/scenarios` |
| Xuất CSV | `GET /api/projects/{id}/scenarios/{sid}/export.csv` |
