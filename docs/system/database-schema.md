# Database schema (PostgreSQL)

Định nghĩa đầy đủ: `src/database/schema_postgres.sql` (bản dump `pg_dump --schema-only`, đã ở phiên bản mới nhất, kèm dữ liệu khởi tạo của `app_settings`).
Phiên bản schema hiện tại: **12**, lưu ở `_meta.schema_version`.

## Cập nhật và tạo database

| Tình huống | Cách làm |
| --- | --- |
| Database mới | `psql -d <db> -f src/database/schema_postgres.sql` (file đã ghi `schema_version = 12`) |
| Database cũ | `python -m src.database.setup_database --migrate` — chạy các file `src/database/sql/NNN_*.sql` còn thiếu, mỗi file trong một transaction cùng với việc tăng phiên bản |
| Database test (`MMM_test`) | Xóa và tạo lại từ `schema_postgres.sql` |

Thêm thay đổi schema: tạo file `src/database/sql/NNN_mo_ta.sql` (số liên tiếp), chạy migration trên một database thử, rồi sinh lại `schema_postgres.sql` bằng `pg_dump --schema-only --no-owner --no-privileges`. Giữ khối cuối file gồm dữ liệu khởi tạo (`app_settings`) và `INSERT INTO public._meta … schema_version`, vì `--schema-only` không xuất dữ liệu.

## Quan hệ chính

- **Doanh nghiệp** (`organisations`) và **tệp** (`datasets`) tồn tại độc lập, quan hệ nhiều–nhiều.
- **Dự án** (`projects`) là bảng nối: `organisation_id` + `dataset_id`, cặp này duy nhất. Dự án được tạo (tên, mô tả) trước khi điền hồ sơ và chọn tệp ở Bước 1, nên hai cột được phép NULL lúc đầu.
- Một tệp dùng được cho nhiều dự án; mỗi dự án ánh xạ cột riêng (`column_mappings`).
- Tệp đang được dự án dùng thì không xóa được (FK `ON DELETE RESTRICT`, API trả 409).

## Bảng

| Bảng | Nội dung | Ghi chú |
| --- | --- | --- |
| `_meta` | Khóa–giá trị hệ thống | `schema_version` |
| `users` | Người dùng | `failed_login_count`, `locked_until` cho khóa đăng nhập 15 phút; `role` `user`/`admin` (mặc định `user`, migration 012); `is_active = false` là tài khoản bị admin khóa; `is_verified` true sau khi mở liên kết xác minh hoặc đặt lại mật khẩu, về false khi đổi email |
| `auth_tokens` | Token xác minh email, quên mật khẩu (`purpose` = `verify_email` \| `password_reset`) | Chỉ lưu SHA-256 (`token_hash`, unique `auth_tokens_token_hash_key`); `expires_at`, `used_at` (dùng một lần, token mới vô hiệu token cũ cùng loại; chỉ mục `idx_auth_tokens_user (user_id, purpose, created_at DESC)`). Xem `docs/system/email.md` |
| `app_settings` | Cài đặt hệ thống (khóa → jsonb) | Mặc định: `max_parallel_fits` = 1, `browser_notifications` = false, `number_format` = "vi-VN" |
| `verticals` | Danh mục ngành | Tên duy nhất theo `lower(btrim(name))`. Migration 010 (`sql/010_stage1_industries.sql`, cũng có trong `schema_postgres.sql`) thêm sẵn Apparel, Beauty & Fitness, Home & Garden (trùng tên ngành của tệp prior học được) và 15 ngành phụ của dữ liệu giai đoạn 1 |
| `subverticals` | Danh mục ngành phụ | Tên duy nhất trong một ngành |
| `organisations` | Doanh nghiệp | `vertical_id`, `subvertical_id` trỏ danh mục (FK kép); cột văn bản cũ giữ trong giai đoạn chuyển đổi |
| `projects` | Dự án = doanh nghiệp × tệp | Trạng thái: `draft`, `processing`, `error`, `completed`; lưu trữ dùng `archived_at` |
| `project_steps` | Trạng thái 6 bước của dự án | Trigger tạo 6 dòng khi tạo dự án |
| `datasets` | Tệp dữ liệu và các phiên bản sửa | Không gắn doanh nghiệp |
| `dataset_columns` | Hồ sơ cột của tệp (kiểu, thiếu, min/max…) | Theo tệp |
| `column_mappings` | Ánh xạ cột → vai trò, theo dự án | Vai trò: `date`, `gross_price`, `discount`, `channel`, `currency` |
| `channel_groups`, `channel_group_members` | Gộp nhóm kênh | Trạng thái `draft` / `applied`; một kênh chỉ thuộc một nhóm |
| `data_fixes` | Thao tác sửa dữ liệu, hoàn tác được | Xem "Sửa dữ liệu" |
| `revenue_anomalies` | Quyết định về đổi chế độ doanh thu, theo dự án | Xem "Biến động doanh thu" |
| `calendar_events` | Sự kiện lịch lặp hằng năm, theo dự án | Xem "Sự kiện lịch" |
| `channel_transforms` | Adstock, bão hòa, prior ROI từng kênh (sau gộp) | Khóa `(project_id, channel_name)`. Từ migration 012 không còn CHECK cố định cho `adstock`/`saturation`: service kiểm tra theo hàm đang bật trong `transform_functions`. CHECK `roi_prior.source` nhận `learned`, `default`, `manual` (và `hierarchical` của dòng cũ) |
| `pipeline_runs` | Hàng đợi job nền (fit, tối ưu, báo cáo) | Xem "Job nền" |
| `models` | Mô hình đã fit (lần fit) | `run_id`, `convergence_ok`, `unreliable_acknowledged_at/by` |
| `model_metrics` | Chỉ số mô hình | UNIQUE `(model_id, metric_name, fold)` |
| `model_coefficients` | Hệ số / tham số | |
| `model_roi` | ROI theo kênh | HDI, mROI, `prob_roi_gt_1`, `evidence_status`, tỷ lệ đóng góp kèm HDI. Mỗi kênh một hàng `level = 'global'`; thêm một hàng `level = 'total'` (`channel_name = '__total__'`, không có mROI) cho tổng mọi kênh tính theo từng draw. Lần fit cũ không có hàng tổng |
| `model_artifacts` | Đường dẫn file kết quả lớn | UNIQUE `(model_id, kind)`; `diagnostics` là JSON chẩn đoán từng tham số, lưu qua `file_storage` |
| `model_config_confirmations` | Mã băm cấu hình mô hình người dùng đã xác nhận (migration 008) | PK `project_id`; fit chỉ bắt đầu khi mã băm hiện tại khớp |
| `future_events` | Sự kiện tương lai cho Bước 6 (migration 009). Từ 15/11 không còn dùng: đã bỏ endpoint và giao diện; bảng giữ lại để không phải đổi schema | PK `event_id`; FK `project_id` (xóa theo dự án) |
| `budget_scenarios` | Kịch bản ngân sách đã lưu, `payload` là JSON của kịch bản (migration 009) | PK `scenario_id`; FK `project_id` (xóa theo dự án) |
| `activity_log` | Nhật ký hoạt động | Xem "Nhật ký hoạt động" |
| `scenarios` | Kịch bản ngân sách | |
| `prior_categories` | Phân loại prior (khu quản trị, migration 012) | `code` duy nhất; ban đầu `roi`, `adstock`, `saturation`, `baseline`, `noise` |
| `priors` | Danh mục prior | Xem "Khu quản trị" |
| `transform_functions` | Danh mục hàm adstock/bão hòa cho Bước 3 | UNIQUE `(kind, code)`; mỗi `kind` tối đa một `is_default` (chỉ mục duy nhất có điều kiện), hàm mặc định phải đang bật |
| `sampler_profiles` | Bộ cấu hình sampler | `code` duy nhất; tối đa một `is_default`; ban đầu `standard` (mặc định) và `fast` từ `configs/model_config.yaml` |
| `admin_audit_log` | Nhật ký thao tác của admin | `user_id` (NULL khi chạy từ dòng lệnh), `action`, `entity`, `entity_id`, `before`, `after` (jsonb) |

## Job nền (`pipeline_runs`)

Trạng thái: `queued` → `running` → `succeeded` | `failed` | `cancelled`; khi người dùng bấm dừng: `running` → `cancelling` → `cancelled` (job còn `queued` thì `cancelled` ngay). API trả cho giao diện `stopping` / `stopped` thay cho `cancelling` / `cancelled`.

- Worker nhận job bằng `UPDATE … WHERE run_id = (SELECT … FOR UPDATE SKIP LOCKED LIMIT 1)`, nên hai worker không nhận trùng một job.
- Mỗi dự án chỉ một fit đang `queued`/`running`/`cancelling` (partial unique index); tạo fit thứ hai trả `DuplicateError` → API 409.
- Worker gửi heartbeat mỗi `heartbeat_interval_seconds` (`configs/worker.yaml`, 30 giây). Kết quả heartbeat cho biết người dùng đã yêu cầu dừng chưa, hoặc worker đã mất quyền giữ job.
- Job `running`/`cancelling` không có heartbeat quá `stale_after_seconds` (300 giây) bị chuyển `failed`. **Không tự chạy lại**: lần chạy lại là một dòng mới với `attempt` + 1.
- Lỗi: `error_message` (văn bản) và `error_detail` (jsonb `{category, step, target, message, raw}`).
- `config_hash`: hash cấu hình người dùng đã xác nhận ở Bước 4a.
- Trạng thái của `models` (dòng có `run_id` trùng) được cập nhật trong cùng transaction với `pipeline_runs`.

Code: `src/database/repositories/pipeline_run_repository.py`.

## Trạng thái mô hình (`models.status`)

| Giá trị | Ý nghĩa |
| --- | --- |
| `pending` | Đã tạo, chờ worker |
| `training` | Worker đang fit |
| `ready` | Fit xong và đạt ngưỡng hội tụ D17 |
| `not_converged` | Fit xong nhưng không đạt D17 (`convergence_ok = false`); người dùng có thể bấm "Vẫn xem" → `unreliable_acknowledged_at` |
| `cancelled` | Người dùng dừng |
| `failed` | Lỗi, gồm cả worker dừng giữa chừng |

## Trạng thái bước (`project_steps`)

Bước theo thứ tự: `upload_mapping`, `data_quality`, `feature_engineering`, `modeling`, `reporting`, `optimization`.
Trạng thái: `not_started`, `in_progress`, `done`, `stale`, `error`.

Khi một bước được đặt `done` với kết quả mới, mọi bước phía sau đang `done` chuyển `stale`; kết quả cũ không bị xóa. Code: `src/database/repositories/project_step_repository.py`.

## Phiên bản dữ liệu và sửa dữ liệu (`datasets`, `data_fixes`)

- Tệp gốc: `parent_dataset_id IS NULL`, `version = 1`, `file_hash` duy nhất trong các tệp gốc.
- Bản sửa: có `parent_dataset_id`, `version > 1`; được phép trùng hash. Bản sửa thuộc dự án đã tạo ra nó (`data_fixes.project_id`), nên sửa ở dự án A không ảnh hưởng dự án B.
- `data_fixes.action` (giống giao diện Bước 2): `fill_zero`, `fill_mean`, `fill_median`, `interpolate`, `keep`, `delete_rows`, `merge_duplicates`, `keep_first`, `set_value`, `clip`, và `edit_cells` cho sửa ô thủ công trong DataEditor. Cột: `columns` (text[]), `row_selector` (jsonb), `value` (jsonb), `n_rows`, `user_id`.
- Hoàn tác: `undone_at`, `undone_by`.

## Biến động doanh thu (`revenue_anomalies`)

Gắn theo dự án (`project_id`, xóa theo dự án; migration 011), khóa duy nhất `(project_id, kind, day)`. `dataset_id` là tệp gốc lúc quyết định. Mọi quyết định của dự án bị xóa khi dữ liệu Bước 2 đổi (thêm hoặc hoàn tác bản sửa, đổi ánh xạ hoặc đổi tệp), vì đổi chế độ được phát hiện trên dữ liệu đã sửa. Dòng `spike` là dữ liệu cũ: từ G5 không còn ghi và mô hình bỏ qua. `kind`:

| `kind` | `decision` | Trường bắt buộc khi quyết định |
| --- | --- | --- |
| `spike` (ngày gai) | `pending` → `event` hoặc `ignore` | `event`: `event_type` (người dùng tự nhập, không giới hạn giá trị) và `event_name` |
| `regime` (đổi chế độ) | `pending` → `keep` hoặc `regime_shift` | `regime_shift`: `start_date`; tùy chọn `reason`, `note` |

Số liệu phát hiện: `ratio` (so với nền), `robust_z`, `spend_ratio` (chi tiêu QC so với TB 28 ngày), `yoy_pct` (so cùng kỳ). `decided_at` có giá trị khi và chỉ khi đã quyết định.

## Sự kiện lịch (`calendar_events`)

Theo dự án. `rule` (jsonb) có `type` ∈ `fixed`, `nth_weekday`, `lunar`; các trường còn lại theo tài liệu giao diện. `enabled` bật/tắt. Sự kiện trong bộ khởi đầu có `is_default = true` và giữ quy tắc gốc ở `default_rule` (không còn chức năng khôi phục, cột giữ lại để biết nguồn gốc); sự kiện tự thêm không có `default_rule`. Mọi sự kiện đều sửa và xóa được. Bộ khởi đầu chỉ được tạo khi dự án chưa có dòng nào và bước `feature_engineering` còn `not_started`; lần xóa đầu tiên chuyển bước sang `in_progress`, nên dự án đã xóa hết sự kiện sẽ không có cờ sự kiện lịch khi fit.

## Nhật ký hoạt động (`activity_log`)

Mọi API ghi thêm một dòng. `category` ∈ `data`, `decision`, `fit`, `export` (Dữ liệu, Quyết định, Fit, Xuất); `action`, `entity_type`, `entity_id`, `detail` (jsonb). Xóa dự án không xóa nhật ký (`project_id` → NULL).

## Kết quả mô hình

- `model_metrics.fold`: 0 là chỉ số tổng hợp hoặc không theo fold (R-hat, ESS); 1…n là từng fold rolling-origin.
- `model_roi.evidence_status` ∈ `supported`, `weak`, `placebo_fail`. API trả cho giao diện `sufficient` (= `supported`) hoặc `insufficient` (= `weak`, `placebo_fail`).
- `model_artifacts.kind`: `trace`, `decomposition`, `response_curve`, `diagnostics`, `report`. `path` là đường dẫn tương đối; backend phải kiểm tra đường dẫn nằm trong thư mục cho phép trước khi đọc.

## Khu quản trị (migration 012)

Đặc tả ở `docs/system/admin.md`. Dữ liệu ban đầu nạp từ các giá trị trước đây cố định trong code: prior adstock/bão hòa (nay ở registry của engine `src/pipeline/modeling/registry.py`), prior ROI mặc định `roi.default` (LogNormal, trung vị 2,0; HDI 1,2 – 3,1, dải này giữ trong `meta`), 4 hàm `geometric`, `weibull`, `hill`, `logistic` (mặc định `geometric`, `hill`) và 2 bộ sampler.

- `priors`: `code` duy nhất, `category_id` (FK `ON DELETE RESTRICT`), `target` (tham số áp dụng, ví dụ `roi`, `adstock.weibull.shape`), `distribution` (tên phân phối PyMC), `params` (jsonb), `scope` `global`/`industry`/`channel`/`industry_channel` (CHECK: `industry` có khi và chỉ khi scope theo ngành, `channel` tương tự), `source` `default`/`learned`/`manual`, `status` `draft`/`active`/`archived`, `meta` (jsonb: trung vị, HDI và số công ty của tệp prior học được), `created_by`, `updated_by` (id người dùng, không có khóa ngoại để danh mục giữ nguyên khi xóa tài khoản). Ứng dụng đọc prior ROI mặc định (`target = roi`, `scope = global`, `active`) và prior học được (`target = roi`, `scope = industry_channel`, `active`) từ đây; bảng chưa có các prior đó thì dùng tệp CSV và hằng số như trước.
- `transform_functions.params`: mảng `[{name, label, prior_id}]` theo thứ tự tham số của hàm trong engine; `prior_id` NULL thì dùng prior mặc định của engine. Không có khóa ngoại tới `priors` (nằm trong jsonb), nên service chặn xóa prior đang được gán.
- Thay đổi danh mục chỉ ảnh hưởng lần fit mới: prior và bộ sampler được chụp vào cấu hình khi dựng (`config_hash`), lần fit cũ giữ bản chụp trong `pipeline_runs.config_json` và `models`.

## Chưa làm

- Bảng `hierarchy_priors` và `models.prior_source_model_id` (T7, cấp `prior_source` cho hồ sơ doanh nghiệp): hoãn tới sau Chặng 3–4.
- Đăng nhập Google (liên kết tài khoản): không làm.
- Đặt `organisations.vertical_id`, `subvertical_id` thành NOT NULL và bỏ cột văn bản cũ: sau khi mọi code đọc/ghi qua id.
