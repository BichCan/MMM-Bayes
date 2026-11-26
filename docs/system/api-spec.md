# Đặc tả API

Backend FastAPI (`src/api/`), chạy bằng `uv run uvicorn src.api.app:app --reload --port 8000`. Tài liệu tương tác tự sinh ở `/docs`. Giao diện gọi qua `webapp/src/api/*.js`; mỗi endpoint ở đó có cờ `implemented` (đã có ở backend hay còn dữ liệu giả). Khi thêm hoặc đổi endpoint, cập nhật cả hai nơi và file này.

## Quy ước chung

- **Xác thực:** cookie phiên `mmm_session` (Starlette `SessionMiddleware`, 8 giờ). Mọi endpoint ngoài `/api/health`, `/api/auth/register`, `/api/auth/login`, `/api/auth/password-reset`, `/api/auth/password-reset/confirm`, `/api/auth/verify-email` cần đăng nhập; thiếu thì trả `401 {"error": "Chưa đăng nhập."}`. Dữ liệu luôn lọc theo người dùng trong phiên.
- **Lỗi:** JSON `{"error": "<thông báo tiếng Việt>"}`. Mã thường gặp: `400` dữ liệu không hợp lệ, `401` chưa đăng nhập, `403` không đủ quyền hoặc sai mật khẩu hiện tại, `404` không tìm thấy, `409` xung đột, `413` tệp quá lớn, `422` sai định dạng, `429` nhập sai quá nhiều lần (kèm header `Retry-After` tính bằng giây), `503` chỉ khi không kết nối được cơ sở dữ liệu (hoặc hết kết nối trong nhóm). Lỗi DB khác: `409` khi trùng hoặc vướng khóa ngoại, `500` cho lỗi còn lại (chi tiết ghi vào log máy chủ, không trả cho giao diện).
- **Đường dẫn theo dự án:** `/api/projects/{id}/...`; `{id}` là `project_id` (số nguyên). Một dự án chọn một tệp dữ liệu; ánh xạ, nhóm kênh, sửa dữ liệu và đặc trưng đều thuộc dự án.
- **Ghi nhật ký:** mọi API ghi thêm một dòng vào `activity_log` (xem `GET /api/activity`).
- **Trạng thái dự án** trả cho giao diện: `draft`, `processing`, `warning`, `error`, `completed`; suy ra mỗi lần đọc từ job đang chạy, `project_steps` và mô hình mới nhất (không lưu cột riêng). `current_step` là bước đầu tiên chưa `done`: `upload`, `quality`, `features`, `modeling`, `reporting`, `optimization`.

## Sức khỏe và xác thực

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/health` | `{"status": "ok"}` |
| POST | `/api/auth/register` | `{email, fullName, password}` (mật khẩu ≥ 12 ký tự) → `201 {user}`, tự đăng nhập. `409` nếu email đã có. Sau khi trả lời, gửi thư xác minh email (xem `docs/system/email.md`) |
| POST | `/api/auth/login` | `{email, password}` → `{user}`; sai thì `401 "Email hoặc mật khẩu không chính xác."`. Giới hạn sai: 5 lần mỗi email và 30 lần mỗi IP trong 15 phút (đổi bằng `LOGIN_MAX_FAILURES`, `LOGIN_MAX_FAILURES_PER_IP`, `LOGIN_WINDOW_SECONDS`); vượt ngưỡng thì `429 "Bạn đã nhập sai quá nhiều lần. Hãy thử lại sau {n} phút."` kèm `Retry-After` (giây), kiểm tra trước khi xét mật khẩu. Đăng nhập đúng xóa số lần sai của email đó. IP lấy từ kết nối; chỉ dùng mục đầu của `X-Forwarded-For` khi `TRUST_PROXY=true`. Bộ đếm nằm trong bộ nhớ của từng tiến trình API (chạy nhiều tiến trình cần kho dùng chung) |
| GET | `/api/auth/me` | `{user}` với `user = {id, email, fullName, role, isVerified}`; `role` là `"user"` hoặc `"admin"`, `isVerified` là boolean (cả hai cũng có trong `user` của register và login) |
| POST | `/api/auth/logout` | `{ok: true}` |
| POST | `/api/auth/password-reset` | Không cần đăng nhập. `{email}` → luôn `200 {ok: true}`, dù email có tài khoản hay không; có tài khoản đang hoạt động thì gửi thư chứa `{APP_BASE_URL}/reset-password?token=...` (hạn 30 phút; liên kết mới làm liên kết cũ hết hiệu lực). Email sai định dạng → `422 "Vui lòng nhập địa chỉ email hợp lệ."`. Mỗi email tối đa 3 yêu cầu / 15 phút: vượt thì vẫn `200` nhưng không gửi. Mỗi IP tối đa 20 yêu cầu / 15 phút: vượt thì `429 "Bạn đã gửi quá nhiều yêu cầu. Hãy thử lại sau {n} phút."` kèm `Retry-After` |
| POST | `/api/auth/password-reset/confirm` | Không cần đăng nhập. `{token, password}` → `200 {ok: true}`. Mật khẩu sai luật (12–128 ký tự, như đăng ký) → `422 "Mật khẩu phải dài từ 12 đến 128 ký tự."` (kiểm tra trước token, token chưa bị dùng). Token sai, đã dùng hoặc hết hạn → `400 "Liên kết đặt lại không hợp lệ hoặc đã hết hạn. Hãy yêu cầu liên kết mới."`. Thành công: đổi mật khẩu, đánh dấu email đã xác minh, vô hiệu các liên kết đặt lại khác, xóa khóa đăng nhập sai của email, ghi nhật ký `password_reset`. Không tự đăng nhập |
| POST | `/api/auth/verify-email` | Không cần đăng nhập. `{token}` → `200 {ok: true, email}`; token sai, đã dùng hoặc hết hạn (24 giờ) → `400 "Liên kết xác minh không hợp lệ hoặc đã hết hạn."`. Đổi email làm mọi liên kết xác minh cũ hết hiệu lực. Ghi nhật ký `email_verified` |
| POST | `/api/auth/verify-email/resend` | Cần đăng nhập (`401` nếu chưa). → `200 {ok: true}` và gửi lại thư xác minh tới email hiện tại; đã xác minh → `200 {ok: true, alreadyVerified: true}` (không gửi). Tối đa 1 lần / 60 giây và 5 lần / giờ mỗi tài khoản: vượt thì `429 "Bạn đã gửi quá nhiều yêu cầu. Hãy thử lại sau {n} giây."` (hoặc `{n} phút.` khi chờ từ 60 giây) kèm `Retry-After` |

## Tổng quan và hệ thống

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/overview` | `{projects_total, by_status{completed,processing,draft,warning,error}, trusted_projects, running_fits, running_fit_project{id,name,progress}\|null, needs_attention{data_warnings,errors}}` |
| GET | `/api/dashboard/overview` | Bản cũ (số tệp, mô hình, chi tiêu theo tiền tệ); giao diện không còn dùng |
| GET | `/api/workers/status` | `{backend: "online", running_jobs, queued_jobs, max_parallel_jobs}` |
| GET | `/api/activity` | Tham số: `type` (`data`/`decision`/`fit`/`export`), `project`, `days` (`7`/`30`), `limit`. → `[{id, at, type, action, detail, project_id, project_name, result}]` |

## Dự án và hồ sơ doanh nghiệp

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/projects` | Tham số: `q`, `status`, `step`, `limit`. → `{items:[project], total}` |
| POST | `/api/projects` | `{name, description?}` → `201 project`. Tạo trước khi có hồ sơ doanh nghiệp |
| GET | `/api/projects/{id}` | `project = {id, name, description, status, current_step, step_index, company{name,industry,subindustry}\|null, updated_at}` |
| PUT | `/api/projects/{id}` | `{name?, description?}` → project. Trường không gửi thì giữ nguyên. 400 khi tên rỗng hoặc dài hơn 255 ký tự. Ghi nhật ký khi đổi tên |
| DELETE | `/api/projects/{id}` | Xóa dự án, mô hình, các phiên bản dữ liệu đã sửa và tệp của chúng trong một giao dịch (mô hình xóa trước phiên bản dữ liệu; tệp lưu trữ xóa sau khi giao dịch ghi xong). Tệp gốc và hồ sơ doanh nghiệp giữ lại |
| GET | `/api/projects/{id}/company-profile` | `{name, industry_id, subindustry_id, new_subindustry_name, currency, saved_at, prior_source}` |
| PUT | `/api/projects/{id}/company-profile` | Cùng dạng. Bắt buộc: tên, ngành, ngành phụ, tiền tệ (3 chữ cái). `subindustry_id = "__new__"` kèm `new_subindustry_name` để tạo ngành phụ mới; `industry_id = "__new__"` kèm `new_industry_name` để tạo ngành mới (lưu vào bảng `verticals`, dùng chung, trùng tên không phân biệt hoa thường thì dùng lại ngành cũ) và bắt buộc đi với ngành phụ mới. Tên tối đa 100 ký tự. Ngành không có trong bảng prior học được thì mọi kênh dùng prior mặc định (`fallback_reason` nêu tên ngành) |
| GET | `/api/hierarchy/catalog` | `{model_version, industries:[{id,name,subindustries:[{id,name,n_companies}]}], currencies}` |

## Tệp dữ liệu

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/files` | Tham số: `q`, `project`. → `[{id, name, uploaded_at, size_bytes, rows, cols, date_from, date_to, project_id, project_name, read_ok, read_error}]`. Chỉ gồm tệp gốc |
| POST | `/api/files?name=<tên>.csv` | **Thân yêu cầu là nội dung tệp** (`Content-Type: application/octet-stream`), không dùng multipart. Tối đa 50 MB. → `201` một mục như trên. Tệp không đọc được vẫn được lưu với `read_ok: false` |
| GET | `/api/files/{id}/download` | Tải tệp gốc của chính người dùng. → nội dung tệp, `Content-Type` theo định dạng (`csv` → `text/csv; charset=utf-8`, `xlsx`, `xls`, `parquet`, còn lại `application/octet-stream`), `Content-Disposition: attachment; filename="<tên ASCII>"; filename*=UTF-8''<tên gốc mã hóa %>`, `Cache-Control: no-store`. `404 "Không tìm thấy tệp."` nếu không phải tệp của người dùng; `404 "Tệp gốc không còn trên kho lưu trữ."` nếu dữ liệu đã mất trên kho (local hoặc R2) hoặc tệp cũ không có `storage_key` |
| DELETE | `/api/files/{id}` | `409` nếu một dự án đang dùng tệp. `409` nếu `id` là một phiên bản sửa (không xóa riêng được). Xóa cả tệp đã lưu và các phiên bản sửa |
| DELETE | `/api/data` | Xóa mọi dự án, mô hình, tệp, doanh nghiệp và nhật ký của người dùng hiện tại (không xóa tài khoản) |

Tệp lưu qua `src/services/file_storage.py`: `local` (`storage/uploads/user_<id>/`) khi phát triển, Cloudflare R2 khi triển khai (`FILE_STORAGE=r2`, xem `docs/system/storage.md`); cơ sở dữ liệu chỉ giữ metadata và `storage_key`.

## Bước 1 — Ánh xạ cột và nhóm kênh

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/projects/{id}/dataset` | `null` nếu chưa chọn tệp, ngược lại `{id, project_id, file_id, file_name, encoding, delimiter, rows, columns:[{name,dtype,sample}], mapping, groups, low_spend_channels}`. `dtype` là `date`/`number`/`text`. `low_spend_channels` cùng dạng với PUT mapping, tính theo ánh xạ đã lưu (rỗng khi ánh xạ mới là gợi ý), để cảnh báo còn sau khi tải lại trang |
| POST | `/api/projects/{id}/datasets` | `{file_id}` → dataset như trên. Đổi tệp thì bỏ ánh xạ, nhóm kênh và bản sửa cũ |
| GET | `/api/projects/{id}/columns` | `?unmapped=true` chỉ trả cột chưa dùng |
| PUT | `/api/projects/{id}/mapping` | `{date, revenue, discount?, channels:[{name, column}]}` → dataset (như GET, kèm `low_spend_channels: [{name, column, share}]`): kênh có chi dương nhưng dưới `engine.drop_channel_below_share` (0,1%) tổng chi, để giao diện đề xuất xóa; backend không tự xóa, và `build_design` vẫn loại các kênh này khi fit. Bắt buộc ngày, doanh thu và ≥ 1 kênh |
| GET | `/api/projects/{id}/components` | `{target, discount, channels}`, mỗi mục `{enabled, reason}` (`channels` thêm `count` = số kênh mô hình thấy) |
| POST | `/api/projects/{id}/channel-groups` | `{name, channel_ids:[≥2], column_name?}` → `201 {id,name,column_name,channel_ids,status}` |
| PUT | `/api/projects/{id}/channel-groups/{gid}` | `{name?, column_name?, channel_ids?, status?}`; `status` là `draft` hoặc `applied` |
| DELETE | `/api/projects/{id}/channel-groups/{gid}` | |

`mapping = {date, revenue, discount, channels:[{id,name,column}], saved_at}`. Khi chưa lưu, `saved_at = null` và các trường là **gợi ý theo tên cột**. Vai trò lưu trong `column_mappings`: `revenue` → `gross_price`, `discount` → `discount`. Khi có cột giảm giá, doanh thu trong tệp được hiểu là doanh thu gộp và doanh thu thực thu = gộp − giảm giá. Lưu ánh xạ đặt bước `upload_mapping` là xong; đổi vai trò cột thì xóa các bản sửa ở bước 2. Một kênh chỉ thuộc một nhóm; nhóm còn dưới 2 kênh bị xóa.

## Bước 2 — Chất lượng dữ liệu

Mọi endpoint cần ánh xạ đã lưu (`400` nếu chưa). Dữ liệu làm việc là phiên bản mới nhất sau các bản sửa; tệp gốc không đổi. Mỗi bản sửa tạo một phiên bản Parquet (`datasets.parent_dataset_id`, `version`) và một dòng `data_fixes` lưu "bản vá"; phiên bản đang dùng nằm ở `project_steps.dataset_id` của bước `data_quality`. `row_id` là số thứ tự dòng trong tệp gốc và không đổi qua các phiên bản. Tần suất dữ liệu (ngày, tuần…) được suy ra từ khoảng cách điển hình giữa các ngày.

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| POST | `/api/projects/{id}/quality/run` | Đặt bước đang làm; `{ok: true}` |
| POST | `/api/projects/{id}/quality/complete` | `409` (kèm thông báo nêu lý do) nếu còn lỗi cấu trúc, cột doanh thu không có giá trị dương nào, còn kỳ chưa có doanh thu, hoặc còn bất kỳ ô trống / ngày thiếu nào ở các cột số (phải điền hoặc xóa dòng); ngược lại đặt bước xong và trả `{ok, warnings[]}` (`warnings` hiện luôn rỗng, giữ cho các cảnh báo không chặn về sau) |
| GET | `.../quality/structural` | `[{kind:"duplicate", date, count, row_ids}\|{kind:"negative", col, label, date, row_id, value}]` |
| GET | `.../quality/reliability` | `[{id, label, status: ok\|warn, value, note, fix?}]` (độ dài chuỗi, kênh dùng được, liên tục, doanh thu ≤ 0). Doanh thu ≤ 0 tính trên doanh thu thực thu |
| GET | `.../quality/missing` | `[{key, col, label, kind, count, ratio, longest, suggestion, hint, handled}]`; thêm dòng `__dates__` cho ngày thiếu cả dòng |
| GET | `.../quality/outliers` | Tham số `method` (`iqr`/`mad`), `k`. → `[{row_id, date, col, label, value, typical, ratio, hint}]`; bỏ các ô đã "giữ nguyên" |
| GET | `.../quality/actions` | Lịch sử chưa hoàn tác, mới nhất trước: `[{id, at, summary, undoable}]`; chỉ thao tác mới nhất có `undoable: true` |
| POST | `.../quality/actions` | `{type, columns?, cells?, dates?, row_ids?, outliers?, value?, clip_factor?, dry_run?}` → `{summary, affected_cells, affected_rows, action_id?}`. `dry_run` chỉ xem trước |
| POST | `.../quality/actions/{aid}/undo` | Hoàn tác thao tác gần nhất: bản làm việc lùi về phiên bản trước nó. Thao tác cũ hơn → `409` |
| GET | `/api/projects/{id}/data` | Bảng dữ liệu: `filter` (`all`/`issues`/`missing`/`outliers`), `q` (ngày), `page`, `focus` (row_id). → `{total, stats, page, page_size, columns:[{key,label,kind}], rows:[{id,date,<cột>,flags}]}` |
| GET | `/api/projects/{id}/data/export` | Tải bản **đã xử lý** sau các bản sửa (`format=csv` mặc định, hoặc `parquet`). Trả tệp đính kèm `<tên tệp gốc>_processed.<định dạng>`: mọi cột của tệp gốc, ngày dạng `YYYY-MM-DD`, không có cột `__row`; CSV có BOM UTF-8 để Excel đọc đúng. Ghi nhật ký loại `export` |
| PATCH | `/api/projects/{id}/data/cells` | `{cells:[{row_id, col, value}], delete_row_ids?}` → `{action_id, summary}`. Giá trị nhận dấu phẩy thập phân; rỗng là xóa giá trị |

Kiểu thao tác (`type`): `fill_zero`, `fill_mean`, `fill_median`, `interpolate`, `keep`, `delete_rows`, `merge_duplicates`, `keep_first`, `set_value`, `replace_median`, `clip`, `fill_missing_dates`. `replace_median` lưu ở `data_fixes.action` là `set_value` và `fill_missing_dates` là `edit_cells`; tên thật nằm ở `value.ui_type`.

## Bước 3 — Tạo đặc trưng

Phát hiện chạy trên doanh thu thực thu sau bước 2. Quyết định đổi chế độ lưu theo tệp gốc (`revenue_anomalies`) nên không mất khi sửa dữ liệu. Ngày gai chỉ để hiển thị (G5): không còn quyết định cho từng gai; ngày đặc biệt muốn đưa vào mô hình được thêm thành sự kiện lịch (kiểu `once` cho sự kiện một lần). Quyết định gai cũ còn trong DB (`kind = 'spike'`) bị bỏ qua khi fit.

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/projects/{id}/revenue-anomalies` | `{series:[{date,revenue}], regimes:[{id,letter,start_date,yoy_pct,spend_pct,decision}], spikes:[{id,date,uplift_pct,spend_ratio,spend_high,calendar_event}]}`. `id` dạng `spike-YYYY-MM-DD` / `regime-YYYY-MM-DD`. Gai không còn trường `decision`; `calendar_event` là tên sự kiện lịch **đang bật** phủ ngày đó (hoặc `null`) |
| PUT | `.../revenue-anomalies/{aid}` | Chỉ cho đổi chế độ (`aid` = `regime-…`); `aid` dạng `spike-…` trả `400`. Đổi chế độ: `{decision: "keep"}` hoặc `{decision: "regime_shift", start_date, reason?, note?}`. `{decision: null}` xóa quyết định |
| GET | `.../calendar-events` | `[{id, name, builtin, enabled, rule, description}]`. Khi dự án chưa có sự kiện nào và người dùng chưa đụng tới bước 3, tự tạo bộ khởi đầu (`builtin = true`): tất cả đều **tắt**: Black Friday (ngày sau Thanksgiving, 1 ngày), Thanksgiving – Cyber Monday (thứ Năm đến thứ Hai, 5 ngày), Christmas (1/12 – 26/12), Memorial Day, Labor Day, Quốc khánh Mỹ (4/7). Mô hình chỉ dùng sự kiện đang bật, nên dự án mới fit không có cờ sự kiện lịch cho tới khi người dùng bật. Dự án đã có sự kiện từ trước giữ nguyên quy tắc cũ. Sau đó danh sách hoàn toàn do người dùng quyết định: xóa hết thì danh sách rỗng và mô hình fit không có cờ sự kiện lịch |
| POST | `.../calendar-events` | `{name, rule}` → `201`; `409` nếu trùng tên |
| PUT | `.../calendar-events/{eid}` | `{name?, rule?, enabled?}` |
| DELETE | `.../calendar-events/{eid}` | Xóa được mọi sự kiện, kể cả sự kiện cuối cùng; bộ khởi đầu không được tạo lại |
| POST | `.../calendar-events/preview` | `{rule}` → `{years:[{year,dates}], note}` cho 2024–2026; kiểu `once` trả năm bắt đầu và năm sau đó (chỉ năm có ngày) |
| GET | `.../channel-transforms` | Mỗi kênh mô hình thấy: `[{channel{id,name,column,group,members?}, adstock, max_lag, saturation, roi_prior, prior_options, resolved_prior, transform_options}]`. `transform_options = {adstock: [{code, name}], saturation: [{code, name}]}` là các hàm đang bật ở khu quản trị (giống nhau ở mọi dòng, để response vẫn là mảng). `channel.id` dạng `ch<mapping_id>` hoặc `g<group_id>`. `prior_options = {learned (hoặc null), learned_unavailable_reason, default}`; `resolved_prior` là prior kênh sẽ dùng với lựa chọn hiện tại. Mỗi prior: `{source, median, hdi_low, hdi_high, mu, sigma, label}`; prior học được có thêm `learned_channel, learned_industry, n_companies, n_companies_channel` (chỉ khi ngành của dự án có trong bảng; dòng "(khác)" của tệp không dùng); prior mặc định dùng thay cho học được có `fallback_reason` |
| PUT | `.../channel-transforms` | `{channels:[{channel_id, adstock, max_lag, saturation, roi_prior}]}` |
| POST | `.../channel-transforms/reset` | Về mặc định |
| POST | `.../channel-transforms/prior-preview` | `{median, hdi_low, hdi_high, channel_id?}` → `{manual, reference, reference_source, reference_label, view}`. `view = {linear, log, summary}`: `linear = {x_min: 0, x_max, curves: {manual, reference}}` là 61 điểm `{x: ROI, y: mật độ ROI}`, `x_max` = 1,25 × cận trên HDI lớn nhất; `log = {x_min, x_max, curves}` là 61 điểm cách đều trên thang log, `y` là mật độ của ln ROI (đường hình chuông), từ cận dưới ÷ 2 tới cận trên × 2; `summary = {manual, reference}` mỗi cái `{median, hdi_low, hdi_high}`. Giao diện mặc định trục thường, có nút chuyển trục log. `manual`, `reference` ở ngoài là bản sao `view.linear.curves` cho giao diện cũ. `reference` là prior kênh `channel_id` dùng khi không nhập tay (học được nếu có, không thì mặc định chung) |
| POST | `.../features/complete` | Đặt bước xong, trả `{ok: true}`; không còn kiểm ngày gai |

`rule` có bốn kiểu: `{type:"fixed", day, month, duration_days}`, `{type:"nth_weekday", weekday (0 = Chủ Nhật), nth (1–4 hoặc "last"), month, offset_days, duration_days}`, `{type:"lunar", day, month, duration_days}`, `{type:"once", start_date ("YYYY-MM-DD"), duration_days}` (sự kiện một lần, có thể vắt qua năm; `description` dạng "Một lần: 10/03/2025, kéo dài 3 ngày"). `duration_days` từ 1 đến 30. Cờ sự kiện phủ mọi ngày của sự kiện. `adstock`, `saturation`: mã của một hàm đang bật trong danh mục `transform_functions` (khu quản trị; ban đầu `geometric`/`weibull` và `hill`/`logistic`); hàm đã tắt hoặc không có bị từ chối `400`. `max_lag` 1–60. `roi_prior` là `{source:"learned"}` (mặc định), `{source:"default"}` hoặc `{source:"manual", median, hdi_low, hdi_high}` (số dương, `hdi_low < median < hdi_high`). Giá trị `source` khác bị từ chối `400`; dòng lưu từ trước với tên nguồn cũ được đọc như `learned`. Mặc định adstock và bão hòa là hàm `is_default` trong danh mục (ban đầu `geometric` và `hill`), `max_lag` 28 cho mọi kênh.

**Prior ROI.** Nguồn là danh mục prior của khu quản trị (bảng `priors`): prior mặc định là prior `target = roi`, `scope = global`, `status = active`, LogNormal; prior học được là các prior `target = roi`, `scope = industry_channel`, `status = active`, LogNormal. Khi danh mục chưa có các prior đó, dùng như trước: `learned`: LogNormal(`mu_log`, `sd_log`) theo (ngành, kênh) từ `configs/priors/learned_priors_export.csv` (đường dẫn, từ khóa khớp kênh và ngưỡng trong mục `priors` của `configs/model_config.yaml`). Kênh của dự án khớp với kênh học được theo từ khóa trong tên cột rồi tên kênh; ngành ngoài 3 ngành đã học dùng hàng `(khác)`. Dùng prior mặc định chung (trung vị 2,0; HDI 94% 1,2–3,1) khi: tên không khớp rõ (ví dụ chỉ có "meta"), kênh nhóm, kênh chiếm dưới 1% tổng chi, hoặc thiếu tệp. `manual` luôn thắng.

## Bước 4 — Huấn luyện mô hình

Cấu hình đọc từ Bước 1–3, không lưu riêng; `config_hash` là SHA-256 của phần cấu hình ảnh hưởng đến fit (phiên bản dữ liệu làm việc, kênh, adstock/bão hòa/prior, sự kiện, lịch, đổi chế độ, sampler). Mỗi lần fit là một dòng `models` cộng một job trong `pipeline_runs`; API chỉ xếp hàng, **worker chạy riêng** (`uv run python -m src.worker`) lấy job và chạy. Đóng tab hay khởi động lại API không làm mất fit.

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/projects/{id}/model-config` | `{config_hash, confirmed, components[], prior_source, estimate_minutes, sampler}`. `404` nếu chưa có ánh xạ cột. `components[]` mỗi mục `{id, label, enabled, note, reason?, fix?{step,label}, channels?}`; không còn mục `id = "events"` ("Sự kiện đã gán"): sự kiện một lần nằm trong mục `calendar`; mỗi kênh trong `channels` có `prior` (nhãn theo nguồn, ví dụ "Học được: google_search · ngành Apparel · …") và `prior_source` ∈ `learned`/`default`/`manual`. `prior_source = {industry, subindustry, company, model_version, n_companies, sha256, channels_by_source}`. Prior đã chọn cho từng kênh (`roi_prior_resolved`) và `prior_file_sha256` (SHA-256 của tệp, hoặc của các prior học được trong danh mục) nằm trong cấu hình được băm, nên đổi prior làm đổi `config_hash`. Cấu hình còn chụp `channels[].param_priors` (prior `{distribution, params, prior_code}` của từng tham số adstock/bão hòa theo hàm đã chọn) và `sampler` = bộ sampler mặc định trong danh mục (`fast` khi `MMM_SAMPLER=fast`) dạng `{code, name, chains, warmup, draws, target_accept, cores, compile_mode}`; danh mục trống thì `sampler` lấy từ YAML như trước. `409` khi một kênh dùng hàm đã bị tắt ở khu quản trị |
| POST | `/api/projects/{id}/model-config/confirm` | `{config_hash}` → `{confirmed: true}`. `409` nếu cấu hình đã đổi so với lúc mở trang |
| POST | `/api/projects/{id}/fits` | `{config_hash}` → `202 {fit_id, job_id}`. `409` nếu chưa xác nhận, mã băm đã đổi, hoặc dự án đang có một fit chạy. `400` nếu chưa có hồ sơ doanh nghiệp |
| GET | `/api/projects/{id}/fits` | Mới nhất trước: `[{fit_id, job_id, number, started_at, elapsed_s, status, progress, has_error, passed}]`. `passed` là `null` nếu chưa xong |
| GET | `/api/projects/{id}/jobs` | Job đang chạy của dự án hoặc `null` |
| GET | `/api/jobs/{job_id}` | `{job_id, fit_id, number, status, progress, started_at, elapsed_s, eta_s, divergences_so_far, stages[{name,status,pct,seconds}], error?{category,message}}`. `status`: `queued`, `running`, `stopping`, `succeeded`, `failed`, `stopped` |
| GET | `/api/jobs/{job_id}/events` | Server-sent events: gửi lại trạng thái job (cùng dạng trên) mỗi khi đổi, đóng khi job kết thúc. Giao diện hỏi định kỳ 4 giây nếu mất kết nối |
| POST | `/api/jobs/{job_id}/cancel` | Job `queued` dừng ngay; `running` chuyển `stopping` rồi worker dừng ở lần báo tiến độ kế tiếp. `409` nếu job đã kết thúc |
| GET | `/api/jobs/{job_id}/error` | `{category: data\|model, step, target, title, message, raw, failed_stage}`; `404` nếu job không lỗi |
| GET | `/api/fits/{id}/diagnostics` | `{fit_id, number, summary{passed, rhat, ess, divergences}, parameters[{name,rhat,ess_bulk,ess_tail,passed}], acknowledged_unreliable}`. Ngưỡng lấy từ Cài đặt tại thời điểm bắt đầu fit |
| GET | `/api/projects/{id}/fits/latest-result` | Lần fit mới nhất đã có chẩn đoán `{fit_id, number, passed, acknowledged_unreliable}` hoặc `null` |
| POST | `/api/fits/{id}/acknowledge-unreliable` | Chỉ cho lần fit `not_converged`; ghi người xác nhận và nhật ký |

Trạng thái mô hình: `pending` → `training` → `ready` (đạt ngưỡng R-hat/ESS/divergence) hoặc `not_converged` (chạy xong nhưng không đạt; kết quả chỉ mở sau khi người dùng xác nhận "chưa đáng tin"), `failed`, `cancelled`. Không tự chạy lại: job mất heartbeat quá `stale_after_seconds` (`configs/worker.yaml`) bị đánh dấu `failed` và người dùng quyết định chạy lại. Engine mặc định `pymc` (`src/pipeline/modeling/`: `design.py` dựng đầu vào, `model.py` mô hình, `posterior.py` ROI/phân rã/đường cong phản hồi, `pymc_engine.py` chạy NUTS và chẩn đoán, `identification.py` cờ nhận diện yếu); kết quả lưu vào `model_roi`, `model_coefficients`, `model_metrics` và `model_artifacts` (`decomposition`, `response_curve`, `diagnostics`). Prior và cấu trúc đối chiếu với notebook phân cấp mới nhất: doanh thu chia trung vị dương, chi tiêu chia đỉnh của kênh; nền = hệ số chặn N(0,5; 0,5) + trend nội suy giữa các nút cách nhau khoảng 120 ngày (trọng số N(0; 0,3), giữ phẳng sau nút cuối) + Fourier năm và tuần (dữ liệu theo ngày; N(0; 0,1)) + sự kiện và đổi chế độ (N(0; 0,3)); adstock hình học λ ~ Beta(2, 2) với lag mặc định 28; Hill K ~ Beta(2, 2), độ dốc ~ Gamma(3, 2); nhiễu Student-t với ν = 1 + Gamma(2; 0,1) và σ = σ_rel × max(nền; 0,05), σ_rel ~ HalfNormal(0,3). Tham số kênh vẫn là ROI (prior người dùng nhập ở Bước 3); hệ số β của notebook được suy ra là ROI × chi tiêu / (thang doanh thu × tổng đường cong). Kết quả chẩn đoán có thêm `weak_identification`: cờ β gần 0, K quá nhỏ, λ chạm biên, posterior gần như trùng prior; ngưỡng ở `weak_identification` trong `configs/model_config.yaml` là ngưỡng đề xuất, chưa chốt. Doanh thu còn ô thiếu hoặc kênh không biến động chi tiêu làm fit dừng với lỗi dữ liệu trỏ về Bước 2. Bấm dừng khi sampler đang biên dịch (vài phút đầu) chỉ có hiệu lực khi bắt đầu lấy mẫu. `MMM_ENGINE=fake` chỉ để thử hàng đợi, không sinh ROI; `MMM_SAMPLER=fast` dùng bộ sampler `fast` của danh mục (hoặc cấu hình nhẹ trong `configs/model_config.yaml` khi danh mục trống). Prior adstock/bão hòa nêu trên là giá trị ban đầu; fit dùng prior đã chụp trong cấu hình, cấu hình cũ không có thì dùng giá trị ban đầu trong registry của engine (`src/pipeline/modeling/registry.py`).

## Bước 5 — Báo cáo

Chỉ đọc kết quả đã lưu của một lần fit (`ready` hoặc `not_converged`); lần fit khác trạng thái này trả `404`. Không tính lại posterior. Các endpoint lọc theo kỳ nhận `?from=YYYY-MM-DD&to=YYYY-MM-DD`; ROI, ROI biên và đường cong phản hồi chỉ có cho cả giai đoạn huấn luyện nên bỏ qua kỳ.

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/fits/{id}` | `{fit_id, number, project_name, company, industry, subindustry, currency, hdi_prob, reliable, acknowledged_unreliable, channels[{id,name,group}], date_from, date_to, step_days}`. Ba trường cuối là ngày đầu, ngày cuối và bước thời gian (ngày) của dữ liệu huấn luyện; `null` nếu lần fit chưa có phân rã |
| GET | `/api/fits/{id}/summary` | `{revenue_from_ads_pct, roi_total, hdi_method, insufficient_channels[], total_channels}`; số liệu là `{mean, hdi_low, hdi_high}`. `hdi_method`: `per_draw` = HDI của tổng, đọc từ hàng `model_roi` có `level = 'total'` (engine tính theo từng draw: Σ roi·chi / Σ chi và Σ roi·chi / doanh thu quan sát); `per_draw_scaled` = khi chọn kỳ, khoảng của cả cửa sổ được quy theo tỷ trọng trong kỳ (xấp xỉ); `sum_of_bounds` = lần fit cũ chưa có hàng tổng, cộng cận từng kênh nên khoảng rộng hơn thực tế |
| GET | `/api/fits/{id}/roi` | Mỗi kênh `{id,name,group,index,roi,p_gt_1,contribution_pct,mroi,evidence}`; `evidence = "insufficient"` khi HDI chứa 1 và P(ROI>1) trong 10–90%. `contribution_pct` theo kỳ = đóng góp trong kỳ / doanh thu kỳ |
| GET | `/api/fits/{id}/fit-vs-actual` | `{points[{date,actual,pred_mean,pred_low,pred_high}], coverage}`. Dải dự đoán là khoảng phân vị đối xứng (cùng độ tin cậy HDI của lần fit) của phân phối dự đoán hậu nghiệm, gồm cả nhiễu Student-t; `coverage` = tỷ lệ ngày thực tế nằm trong dải, tính lại theo kỳ đang xem. Lần fit lưu trước khi có dải trả `null` |
| GET | `/api/fits/{id}/decomposition` | `{weeks[{week,base,seasonality,events,channels{id→số}}], components[], totals}`. `base` = hệ số chặn + trend; `seasonality` = Fourier năm và tuần; `events` = sự kiện lịch, sự kiện thêm tay và đổi chế độ. `totals` có HDI cho mọi thành phần: HDI cả giai đoạn huấn luyện, nhân theo tỷ lệ của kỳ đang xem (xấp xỉ khi lọc kỳ). Lần fit cũ không tách mùa vụ khỏi sự kiện (gộp vào `seasonality`) và thiếu HDI của nền |
| GET | `/api/fits/{id}/response-curves` | Mỗi kênh `{..., curve[{spend,mean,low,high}], current_spend, current_response, mroi, roi, evidence}`; đơn vị trên ngày |
| POST | `/api/projects/{id}/report/complete` | Đánh dấu Bước 5 xong (nút “Tiếp tục: Tối ưu ngân sách”) → `{ok: true}`. 409 nếu chưa có lần fit để báo cáo: lần fit hoàn tất mới nhất phải đạt chẩn đoán, hoặc người dùng đã chọn vẫn xem. Bước 4 đang `stale` (cấu hình đổi sau lần fit) vẫn hoàn tất được |
| GET | `/api/fits/{id}/report` | Báo cáo PDF (A4, `application/pdf`, `Content-Disposition: attachment`) cho `?from=&to=` như các endpoint trên: trang tóm tắt + bảng ROI, đường fit với thực tế + phân rã theo tuần, đường đáp ứng (6 kênh một trang). Vẽ bằng matplotlib ở backend, ghi nhật ký `export/report_pdf`. 409 nếu lần fit không đạt chẩn đoán mà người dùng chưa chọn vẫn xem |

## Bước 6 — Tối ưu ngân sách

Chạy trên đường cong phản hồi đã lưu của lần fit (xem Bước 5), không fit lại. Đường cong chỉ phủ 0–2 lần chi tiêu đã huấn luyện, nên không kênh nào được phân bổ vượt mức đó; ghi chú của kênh nêu rõ khi chạm giới hạn này. Khoảng HDI được lan truyền từng kênh từ độ rộng dải của đường cong, giả định kênh độc lập và phân phối chuẩn, bỏ qua bất định của nền: là ước lượng gần đúng, không phải hậu nghiệm đầy đủ. Sự kiện tương lai chỉ để ghi nhận, chưa ảnh hưởng con số.

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/fits/{id}/optimize/defaults` | `{from, to, channels[{id,name,index,evidence,group,current_daily}]}`; kỳ gợi ý là 60 ngày ngay sau dữ liệu huấn luyện |
| POST | `/api/fits/{id}/optimize` | Body `{budget, from, to, events[], constraints[{channel,min,max}]}`. Trả `{days, budget, expected_current, expected_proposed, delta{pct,abs}, p_better, channels[{id,name,index,current,proposed,mroi_at_proposed,evidence,note}]}`. `422` khi ràng buộc không khả thi; `400` khi dữ liệu nhập sai. Tính thành công thì đánh dấu Bước 6 (`optimization`) xong. `events` không còn dùng (giao diện không gửi) |
| POST | `/api/fits/{id}/simulate` | Body `{allocation[{channel,amount}], from, to, events[]}`. Trả `{expected, delta, p_better, mroi{id→khoảng}}` so với mức chi hiện tại |
| GET, POST | `/api/projects/{id}/scenarios` | GET trả kịch bản mới nhất trước; POST `{name, ...}` lưu nguyên body vào `budget_scenarios.payload`; `400` nếu body có `budget` và `allocation` mà tổng `manual` lệch ngân sách quá 1 đơn vị |
| DELETE | `/api/projects/{id}/scenarios/{sid}` | Xóa hẳn một kịch bản. `404` nếu không thuộc dự án |

## Cài đặt

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET, PUT | `/api/settings/account` | GET `{full_name, email}`; PUT `{full_name, email, current_password?}`. Đổi sang email khác (so sau khi bỏ khoảng trắng, chữ thường) cần mật khẩu hiện tại: thiếu thì `400 "Nhập mật khẩu hiện tại để đổi email."`, sai thì `403 "Mật khẩu hiện tại không đúng."`; giữ nguyên email thì không cần. Sai mật khẩu ở đây dùng chung giới hạn sai theo tài khoản với `/api/settings/password` (vượt ngưỡng → `429`). `409` nếu email trùng. Đổi email được ghi nhật ký (`email_changed`), đặt `isVerified` về `false`, vô hiệu liên kết xác minh cũ và gửi thư xác minh tới email mới (giao diện nên gọi lại `/api/auth/me`) |
| POST | `/api/settings/password` | `{current_password, new_password}` → `{ok: true}`. `400 "Mật khẩu mới phải dài từ 12 đến 128 ký tự."`; `403 "Mật khẩu hiện tại không đúng."`; `400 "Mật khẩu mới phải khác mật khẩu hiện tại."`. Nhập sai mật khẩu hiện tại tính vào giới hạn sai theo tài khoản (như đăng nhập): vượt ngưỡng thì `429` cùng thông báo và `Retry-After`. Ghi nhật ký `password_changed` |
| GET, PUT | `/api/settings/system` | `{data_dir, parallel_fits (1\|2), browser_notifications, number_format ("vi"\|"en")}`. Lưu ở `app_settings`, **dùng chung toàn hệ thống**. GET cho mọi người đã đăng nhập; PUT chỉ admin, người khác nhận `403 "Chỉ quản trị viên được đổi cài đặt hệ thống."` |
| GET, PUT | `/api/settings/model-defaults` | `{rhat_max (1–1,5), ess_min (≥1), divergences_max (số nguyên ≥0), hdi_prob (0,5–1)}`. Mỗi lần đổi được ghi nhật ký. PUT chỉ admin (`403` như trên) |

## Khu quản trị (`/api/admin/...`)

Hợp đồng chi tiết và quy tắc ở `docs/system/admin.md`. Mọi endpoint trả `401` khi chưa đăng nhập (hoặc tài khoản đã bị khóa), `403` khi không phải admin; vai trò đọc từ DB ở mỗi request. Lỗi kiểm tra dữ liệu trả `422`. Danh sách phân trang nhận `page` ≥ 1 và `page_size` 1–200. Mọi thao tác ghi được lưu vào `admin_audit_log`. Router mỗi module nằm trong `src/api/admin/`, đăng ký trong `MODULES` ở `src/api/admin/__init__.py`.

| Phương thức | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/api/admin/overview` | `{users: {total, admins, locked}, priors: {active, draft}, transforms: {enabled, total}, jobs: {queued, running, failed_24h}}` (`running` gồm cả job đang dừng) |
| GET | `/api/admin/users` | `?q=&role=&status=&page=1&page_size=20` (`status`: `active` hoặc `locked`) → `{items: [{id, email, full_name, role, is_active, is_verified, created_at, last_login_at, project_count}], total, page, page_size}` |
| PATCH | `/api/admin/users/{id}` | `{role?, is_active?}` → `{user}`. `409` khi tự rút quyền, tự khóa, hoặc rút quyền/khóa admin đang hoạt động cuối cùng; `404` khi không có |
| GET | `/api/admin/distributions` | `[{code, label, support, params: [{name, label, min, max, default}]}]` cho `Normal`, `HalfNormal`, `LogNormal`, `Beta`, `Gamma`; `min`, `max` là cận đóng, `null` là không giới hạn |
| GET, POST | `/api/admin/prior-categories` | GET `[{id, code, name, description, prior_count}]`; POST `{code, name, description?}` → `201 {category}`, `409` trùng mã |
| PUT, DELETE | `/api/admin/prior-categories/{id}` | PUT `{name, description?}` → `{category}`; DELETE → `204`, `409` khi còn prior thuộc loại |
| GET | `/api/admin/priors` | `?q=&category_id=&status=&source=&scope=&page=1&page_size=50` → `{items: [Prior], total, page, page_size}` |
| POST | `/api/admin/priors` | `{code, name, category_id, target, distribution, params, scope, industry?, channel?, source, status, description?}` → `201 {prior}`; `422` khi tham số không hợp lệ với phân phối; `409` khi trùng `code`. `industry` bắt buộc với scope `industry`/`industry_channel`, `channel` với `channel`/`industry_channel` (bị bỏ với scope khác) |
| GET, PUT, DELETE | `/api/admin/priors/{id}` | GET `{prior}`; PUT cùng body trừ `code` → `{prior}` (`422` nếu prior đang gán cho tham số hàm biến đổi mà phân phối mới không hợp miền giá trị); DELETE `204`, `409` khi đang được hàm biến đổi dùng |
| POST | `/api/admin/priors/preview` | `{distribution, params}` → `{x: [200 điểm], density, summary: {mean, median, hdi_low, hdi_high}}` (HDI 94%, scipy) |
| POST | `/api/admin/priors/import` | multipart trường `file` (hoặc thân là CSV), định dạng `learned_priors_export.csv`, tối đa 5 MB → `{created, updated, errors: [{line, message}]}`. Mỗi dòng thành prior `learned.roi.<ngành>.<kênh>`, `source = learned`, `scope = industry_channel`, `target = roi`, LogNormal(`mu_log`, `sd_log`), `status = active` khi tạo mới; prior đã có giữ tên, trạng thái, mô tả và chỉ đổi tham số. Tệp sai cột hoặc giá trị: `422` |
| GET, POST | `/api/admin/transforms` | GET `{items: [Transform], available_in_engine: [{kind, code, params: [name]}]}`; POST `{kind, code, name, formula?, description?, params: [{name, label, prior_id}]}` → `201 {transform}` (tạo ở trạng thái tắt); `400` khi `code` không có trong engine, `409` khi đã có trong danh mục, `422` khi tham số không đúng tên của engine hoặc prior không hợp miền giá trị (`prior_id: null` là dùng prior mặc định của engine) |
| PUT, DELETE | `/api/admin/transforms/{id}` | PUT `{name, formula?, description?, params, is_enabled, is_default, sort_order}` → `{transform}`; `is_default: true` tự bỏ cờ mặc định ở các hàm cùng `kind`. `409` khi tắt hàm mặc định, bỏ cờ mặc định mà không đặt hàm khác, tắt hàm cuối cùng đang bật của `kind`, hoặc hàm không còn trong engine. DELETE `204`; `409` khi là mặc định hoặc có dự án đang dùng |
| GET, POST | `/api/admin/sampler-profiles` | GET `[{id, code, name, chains, warmup, draws, target_accept, cores, compile_mode, is_default}]`; POST (thêm `code`) → `201 {profile}` |
| PUT, DELETE | `/api/admin/sampler-profiles/{id}` | PUT → `{profile}`; `is_default: true` tự bỏ cờ ở bộ khác; `409` khi bỏ cờ của bộ mặc định. DELETE `204`, `409` khi xóa bộ mặc định. Giới hạn: `chains` 1–8, `warmup`, `draws` 50–10000, `target_accept` 0,5–0,999, `cores` `"auto"` hoặc 1–64, `compile_mode` `null` hoặc `"NUMBA"` |
| GET | `/api/admin/audit` | `?entity=&page=1&page_size=50` (`entity`: `user`, `prior`, `prior_category`, `transform`, `sampler_profile`) → `{items: [{id, at, user, action, entity, entity_id, before, after}], total, page, page_size}`; `user = {id, email}`, hoặc `null` khi thao tác từ dòng lệnh (`scripts/make_admin.py`) |

`Prior` = `{id, code, name, category: {id, code, name}, target, distribution, params, scope, industry, channel, source, status, description, summary, used_by: [{kind, code}], created_by, updated_by, created_at, updated_at}`; `summary = {median, hdi_low, hdi_high}` (hoặc `null` nếu tham số đã lưu không còn hợp lệ); `created_by`, `updated_by` là email (hoặc `null`). `Transform` = `{id, kind, code, name, formula, description, params: [{name, label, prior}], is_enabled, is_default, sort_order, in_engine, usage_count}` với `prior = {id, code, name, distribution, params}` hoặc `null`; `usage_count` là số dự án đã lưu lựa chọn dùng hàm ở Bước 3.

Tài khoản admin đầu tiên: `uv run python scripts/make_admin.py --email <email>` (tài khoản đã đăng ký).

## Chưa có ở backend

Giao diện vẫn dùng dữ liệu giả cho các phần sau (`implemented: false` trong `webapp/src/api/`):

- Bảng `hierarchy_priors` chưa dùng: prior ROI học được đọc từ tệp `configs/priors/learned_priors_export.csv`.
- Kiểm tra mô hình ngoài hội tụ (ví dụ nền âm, tổng đóng góp > 100% doanh thu) chưa có; "Chẩn đoán đạt" chỉ nói sampler đáng tin.
- Bước 5: so sánh trong ngành (cần `hierarchy_priors`), dải dự đoán của đường fit.
- Bước 6: xuất CSV kịch bản từ backend, tác động của sự kiện tương lai lên dự báo.
- Xác thực mở rộng: ghi nhớ đăng nhập, đồng ý điều khoản, liên kết Google. Chưa có endpoint nào chặn tài khoản chưa xác minh email.
- Xuất CSV nhật ký (`GET /api/activity/export.csv`); hiện giao diện tự dựng tệp.

## TODO theo đặc tả engine (chưa làm, cần quyết định)

- A7: xuất báo cáo PDF đã có (29/11). So sánh trong ngành đã bỏ hẳn (15/11).
- A8: HDI của tổng trong một kỳ là khoảng cả cửa sổ nhân tỷ lệ (xấp xỉ); phân rã theo tuần chưa có HDI. Cần lưu tổng theo tuần theo từng draw nếu muốn chính xác.
- A9: ghi chú xấp xỉ ở bước tối ưu (ghép bất định các kênh như độc lập, bỏ bất định phần nền, nền dự báo là trung bình cửa sổ, sự kiện tương lai không đổi kết quả) chưa hiển thị trên giao diện.
- Nút fit lại khi không đạt D17 (`target_accept` 0,995, draws × 1,5) và tham số `sampler_override` cho từng lần fit.
- Đo lại `estimate` (thời gian fit ước lượng) sau khi `target_accept` mặc định lên 0,99.
