# Khu quản trị (admin)

Kế hoạch đã duyệt ngày 17/11/2026. Admin nằm chung repo và chung app: backend ở `src/api/admin/`, `src/services/admin/` (đường dẫn `/api/admin/...`), frontend ở `webapp/src/pages/admin/` (route `/admin/*`, tải lười). Mọi endpoint admin đi qua `require_admin`, đọc vai trò từ DB ở mỗi request nên rút quyền có hiệu lực ngay.

## Module

Mỗi chức năng là một module: backend có router, service, repository riêng, đăng ký trong danh sách module ở `src/api/admin/__init__.py`; frontend khai báo trong `webapp/src/pages/admin/modules.js` (tên, icon, đường dẫn, trang) và menu, route sinh từ danh sách đó. Thêm module mới (ví dụ "Cấu trúc phân cấp" sau này) chỉ cần thêm một mục.

| Module | Đường dẫn | Nội dung |
| --- | --- | --- |
| Tổng quan | `/admin` | Số người dùng, prior, hàm biến đổi đang bật, hàng đợi fit |
| Người dùng | `/admin/users` | Danh sách, tìm kiếm, lọc; cấp hoặc rút quyền admin; khóa hoặc mở tài khoản |
| Prior | `/admin/priors` | Phân loại, danh mục prior, phân phối và tham số, xem trước, nhập CSV prior học được |
| Hàm biến đổi | `/admin/transforms` | Adstock, bão hòa: bật/tắt, mặc định, nhãn, prior của từng tham số |
| Lấy mẫu | `/admin/sampler` | Bộ cấu hình sampler (chuẩn, nhanh, tự đặt) |
| Nhật ký | `/admin/audit` | Ai sửa gì, giá trị trước và sau |

## Hàm biến đổi và engine

Công thức của hàm nằm trong engine (`src/pipeline/modeling/`), có registry các hàm đã code (hiện có: adstock `geometric`, `weibull`; bão hòa `hill`, `logistic`). Admin không tạo được công thức mới từ giao diện. Thêm một hàm mới gồm hai bước: (1) code hàm và đăng ký vào registry của engine; (2) ở trang Hàm biến đổi, hàm đó hiện trong mục "Có trong engine nhưng chưa có trong danh mục", admin bấm Thêm, đặt tên, gán prior cho tham số và bật. Chỉ hàm đang bật mới hiện cho người dùng chọn ở Bước 3.

## Thay đổi chỉ áp dụng cho lần fit mới

Khi người dùng xác nhận cấu hình ở Bước 4, prior, hàm biến đổi và bộ sampler đang dùng được chụp vào spec (có `config_hash`). Lần fit cũ vẫn tái lập được dù admin sửa danh mục sau đó.

## Bảng mới (migration `012_admin.sql`)

- `users.role`: `user` | `admin`, mặc định `user`. Khóa tài khoản dùng cột `is_active` có sẵn.
- `prior_categories`: phân loại prior (ROI, adstock, bão hòa, nền, nhiễu…).
- `priors`: `code` duy nhất, tên, `category_id`, `target` (tham số áp dụng, ví dụ `roi`, `adstock.weibull.shape`), `distribution`, `params` (jsonb), `scope` (`global` | `industry` | `channel` | `industry_channel`), `industry`, `channel`, `source` (`default` | `learned` | `manual`), `status` (`draft` | `active` | `archived`), mô tả, người tạo, người sửa, thời gian.
- `transform_functions`: `kind` (`adstock` | `saturation`), `code`, tên, công thức hiển thị, mô tả, `params` (jsonb: danh sách `{name, label, prior_id}`), `is_enabled`, `is_default`, `sort_order`.
- `sampler_profiles`: `code`, tên, `chains`, `warmup`, `draws`, `target_accept`, `cores`, `compile_mode`, `is_default`.
- `admin_audit_log`: người sửa, hành động, loại đối tượng, id, giá trị trước và sau (jsonb), thời gian.

Dữ liệu ban đầu nạp từ các giá trị đang cố định trong code (`ADSTOCK_PRIORS`, `SATURATION_PRIORS`, prior ROI mặc định, sampler trong `configs/model_config.yaml`).

Tài khoản admin đầu tiên: `uv run python scripts/make_admin.py --email <email>`. Không tự rút quyền hoặc tự khóa chính mình; không rút quyền admin cuối cùng.

## Hợp đồng API

Mọi endpoint dưới `/api/admin/` trả 401 khi chưa đăng nhập, 403 khi không phải admin. Lỗi dạng `{"error": "..."}` như phần còn lại của API. Thời gian ISO 8601.

### Đăng nhập

`GET /api/auth/me`, `POST /api/auth/login`, `POST /api/auth/register`: `user` có thêm `role` (`"user"` | `"admin"`).

### Tổng quan

`GET /api/admin/overview` → `{users: {total, admins, locked}, priors: {active, draft}, transforms: {enabled, total}, jobs: {queued, running, failed_24h}}`

### Người dùng

- `GET /api/admin/users?q=&role=&status=&page=1&page_size=20` (`status`: `active` | `locked`) → `{items: [{id, email, full_name, role, is_active, is_verified, created_at, last_login_at, project_count}], total, page, page_size}`
- `PATCH /api/admin/users/{id}` body `{role?, is_active?}` → `{user}`. 409 khi tự rút quyền, tự khóa hoặc rút quyền admin cuối cùng; 404 khi không có.

### Phân phối

`GET /api/admin/distributions` → `[{code, label, params: [{name, label, min, max, default}], support}]` với `code` thuộc `Normal`, `HalfNormal`, `LogNormal`, `Beta`, `Gamma`. LogNormal có tham số `mu`, `sigma`; Beta `alpha`, `beta`; Gamma `alpha`, `beta`; Normal `mu`, `sigma`; HalfNormal `sigma`.

### Phân loại prior

- `GET /api/admin/prior-categories` → `[{id, code, name, description, prior_count}]`
- `POST /api/admin/prior-categories` body `{code, name, description?}` → 201 `{category}`
- `PUT /api/admin/prior-categories/{id}` body `{name, description?}` → `{category}`
- `DELETE /api/admin/prior-categories/{id}` → 204; 409 khi còn prior thuộc loại này.

### Prior

- `GET /api/admin/priors?q=&category_id=&status=&source=&scope=&page=1&page_size=50` → `{items: [Prior], total, page, page_size}`
- `GET /api/admin/priors/{id}` → `{prior}`
- `POST /api/admin/priors` body `{code, name, category_id, target, distribution, params, scope, industry?, channel?, source, status, description?}` → 201 `{prior}`. 422 khi tham số không hợp lệ với phân phối; 409 khi trùng `code`.
- `PUT /api/admin/priors/{id}` cùng body (trừ `code`) → `{prior}`
- `DELETE /api/admin/priors/{id}` → 204; 409 khi prior đang được hàm biến đổi dùng (chuyển `archived` thay vì xóa).
- `POST /api/admin/priors/preview` body `{distribution, params}` → `{x: [..], density: [..], summary: {mean, median, hdi_low, hdi_high}}` (HDI 94%).
- `POST /api/admin/priors/import` multipart `file` (CSV đúng định dạng `learned_priors_export.csv`) → `{created, updated, errors: [..]}`; mỗi dòng thành prior `source=learned`, `scope=industry_channel`, `target=roi`, phân phối LogNormal(`mu_log`, `sd_log`).

`Prior` = `{id, code, name, category: {id, code, name}, target, distribution, params, scope, industry, channel, source, status, description, summary: {median, hdi_low, hdi_high}, used_by: [{kind, code}], created_by, updated_by, created_at, updated_at}`

### Hàm biến đổi

- `GET /api/admin/transforms` → `{items: [Transform], available_in_engine: [{kind, code, params: [name]}]}` (`available_in_engine` là hàm engine có mà danh mục chưa có).
- `POST /api/admin/transforms` body `{kind, code, name, formula?, description?, params: [{name, label, prior_id}]}` → 201; 400 khi `code` không có trong engine.
- `PUT /api/admin/transforms/{id}` body `{name, formula?, description?, params, is_enabled, is_default, sort_order}` → `{transform}`. 409 khi tắt hàm mặc định hoặc tắt hàm cuối cùng đang bật của một `kind`.
- `DELETE /api/admin/transforms/{id}` → 204; 409 khi đang là mặc định hoặc dự án nào đang dùng.

`Transform` = `{id, kind, code, name, formula, description, params: [{name, label, prior: {id, code, name, distribution, params}}], is_enabled, is_default, sort_order, in_engine, usage_count}`

### Lấy mẫu

- `GET /api/admin/sampler-profiles` → `[{id, code, name, chains, warmup, draws, target_accept, cores, compile_mode, is_default}]`
- `POST`, `PUT /{id}`, `DELETE /{id}` (409 khi xóa bộ mặc định). Giới hạn: `chains` 1–8, `warmup` và `draws` 50–10000, `target_accept` 0,5–0,999, `cores` là `"auto"` hoặc số 1–64, `compile_mode` là `null` hoặc `"NUMBA"`.
- Biến môi trường `MMM_SAMPLER=fast` vẫn chọn bộ `fast`; còn lại dùng bộ mặc định.

### Nhật ký

`GET /api/admin/audit?entity=&page=1&page_size=50` → `{items: [{id, at, user: {id, email}, action, entity, entity_id, before, after}], total, page, page_size}`; `action` thuộc `create`, `update`, `delete`, `import`, `grant_admin`, `revoke_admin`, `lock`, `unlock`.

### Phía người dùng (Bước 3)

Lựa chọn adstock và bão hòa ở Bước 3 lấy từ các hàm đang bật (endpoint features hiện có trả thêm danh sách `transform_options: {adstock: [{code, name}], saturation: [{code, name}]}`), không còn cố định trong giao diện.

## Ghi chú triển khai backend

- Engine: registry hàm ở `src/pipeline/modeling/registry.py` (mã, tham số, miền giá trị, prior mặc định); registry phân phối ở `src/pipeline/modeling/distributions.py` (kiểm tra tham số, phương sai, HDI, xem trước bằng scipy). `model.py`, `posterior.py`, `identification.py`, `pymc_engine.py` đọc tên tham số từ registry và prior từ cấu hình đã chụp (`channels[].param_priors`); cấu hình cũ không có thì dùng prior mặc định của registry.
- Gán prior cho tham số hàm: phân phối phải hợp miền giá trị của tham số (tham số trong (0, 1) như `alpha`, `ec` chỉ nhận Beta; tham số dương nhận HalfNormal, LogNormal, Gamma, Beta). Sai thì `422`.
- Bước 3: `transform_options` gắn vào từng dòng của `GET /api/projects/{id}/channel-transforms` (response vẫn là mảng). Lựa chọn hàm đã tắt bị từ chối `400` khi lưu; cấu hình đã lưu dùng hàm đã tắt làm `GET /model-config` trả `409` cho tới khi người dùng chọn lại.
- Danh mục trống (DB chưa nạp dữ liệu ban đầu): Bước 3 và Bước 4 dùng registry, tệp CSV prior học được, hằng số prior ROI mặc định và sampler trong `configs/model_config.yaml`, như trước khi có khu quản trị.
- Khóa tài khoản: `/api/auth/me` và mọi endpoint admin từ chối ngay; các endpoint người dùng khác vẫn chỉ kiểm tra phiên (như trước), nên phiên đang mở của tài khoản bị khóa chỉ hết khi giao diện gọi lại `/api/auth/me` hoặc phiên hết hạn.
