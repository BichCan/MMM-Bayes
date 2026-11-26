# Kịch bản test: thao tác admin ảnh hưởng tới giao diện người dùng

Mục tiêu: mỗi thao tác ghi ở khu quản trị (`/admin`) phải cho kết quả đúng ở phía người dùng (nút Quản trị, Bước 3, Bước 4, lần fit), đồng thời không làm hỏng các luồng hiện có. Viết ngày 18/11/2026, theo schema 12.

## Chuẩn bị

**Môi trường.** Nên chạy trên database thử `MMM_test` thay vì `MMM`. Đổi prior mặc định, hàm mặc định hay sampler mặc định sẽ đổi `config_hash` của mọi dự án, và các dự án thật đã xác nhận ở Bước 4 sẽ phải xác nhận lại. Cách chạy: backend trỏ vào `MMM_test` (biến môi trường `DB_NAME`), migrate lên 12, frontend `npm run dev`.

**Tài khoản.**

| Vai | Tài khoản | Ghi chú |
| --- | --- | --- |
| `ADMIN` | tài khoản admin | Dùng cho mọi thao tác ở `/admin` |
| `USER` | tài khoản thường | Mở ở cửa sổ/trình duyệt khác để xem kết quả phía người dùng song song |

Tài khoản thử nên là tài khoản mới tạo riêng cho việc test (đăng ký ở `/register`, rồi `scripts/make_admin.py --email` cho `ADMIN`), không dùng mật khẩu thật dùng ở nơi khác.

**Dữ liệu.** `USER` có một dự án thử `QA admin` đã qua Bước 1–2 với ít nhất 3 kênh, trong đó có kênh tên khớp prior học được (ví dụ `google_search_spend`, `facebook_spend`), và ngành của công ty có trong bảng prior học được. Nếu cần kiểm tra đúng cả trường hợp ngành không có trong bảng thì có thêm dự án thứ hai với ngành khác.

**Ảnh chụp trạng thái ban đầu.** Trước khi test, lưu JSON của `GET /api/admin/priors?page_size=200`, `/transforms`, `/sampler-profiles`, `/prior-categories`, và `GET /api/projects/{id}/model-config` của dự án thử. Sau khi test, trả mọi thứ về đúng trạng thái này (mục H).

Mỗi kịch bản ghi: thao tác ở admin, nơi kiểm tra phía người dùng, kết quả mong đợi. Cột "API" là mã trả về cần thấy khi gọi trực tiếp (đối chiếu ở tab Network).

## A. Phân quyền và lối vào khu quản trị

| ID | Thao tác | Kiểm tra | Mong đợi | API |
| --- | --- | --- | --- | --- |
| A1 | Không | `USER` đăng nhập, xem thanh bên (màn rộng) và menu trên (màn hẹp, 375 px) | Không có mục "Quản trị" ở cả hai chỗ | `GET /api/auth/me` có `role: "user"` |
| A2 | Không | `USER` gõ thẳng `/admin`, `/admin/priors` | Màn "không có quyền", không thấy dữ liệu admin | `GET /api/admin/overview` → 403 |
| A3 | Không | Chưa đăng nhập, mở `/admin` | Chuyển về trang đăng nhập | `/api/admin/*` → 401 |
| A4 | Không | `USER` mở app, xem tab Network | Không tải tệp JS nào của khu admin (`AdminApp`, `PriorsPage`…) | |
| A5 | `ADMIN` cấp quyền admin cho `USER` | `USER` gọi API admin ngay, chưa tải lại trang; sau đó tải lại trang | API trả 200 ngay; sau khi tải lại thì thấy nút "Quản trị" và vào được | `PATCH /users/{id}` → 200 |
| A6 | `ADMIN` rút quyền của `USER` | `USER` thao tác trong `/admin` đang mở; tải lại trang | Request kế tiếp bị 403, giao diện báo lỗi; tải lại thì mất nút, `/admin` báo không có quyền | 200, rồi 403 phía `USER` |
| A7 | `ADMIN` khóa `USER` | `USER` tải lại trang; đăng xuất rồi đăng nhập lại | Tải lại thì về trang đăng nhập; đăng nhập lại bị từ chối với thông báo rõ | `/api/auth/me` → 401 |
| A8 | Như A7 | `USER` đang ở Bước 3, chưa tải lại, bấm lưu | **Đã biết:** request vẫn qua cho tới khi tải lại trang (`require_user` chưa đọc DB). Ghi lại kết quả; không tính là lỗi mới | |
| A9 | `ADMIN` mở khóa `USER` | `USER` đăng nhập lại | Đăng nhập được, dữ liệu dự án còn nguyên | |
| A10 | `ADMIN` tự rút quyền, tự khóa mình | Trang Người dùng | Nút ở dòng của chính mình bị vô hiệu kèm lý do; gọi API thẳng → 409 | 409 |
| A11 | Chỉ còn một admin đang hoạt động, rút quyền hoặc khóa admin đó từ tài khoản admin thứ hai (sau khi tạm cấp quyền) | Trang Người dùng | 409 "admin cuối cùng" | 409 |
| A12 | Sau A5–A11 | Trang Nhật ký, lọc "Người dùng" | Có đủ `grant_admin`, `revoke_admin`, `lock`, `unlock`, đúng người làm và giá trị trước/sau | |

## B. Hàm biến đổi → Bước 3 và Bước 4

| ID | Thao tác | Kiểm tra | Mong đợi | API |
| --- | --- | --- | --- | --- |
| B1 | Không | Bước 3 của `QA admin`, ô chọn adstock và bão hòa | Đúng 4 hàm đang bật, đúng tên và thứ tự `sort_order`; kênh chưa lưu mặc định Geometric và Hill | `channel-transforms` có `transform_options` |
| B2 | Đổi tên "Weibull" thành "Weibull (thử)" | Tải lại Bước 3 | Ô chọn hiện tên mới | PUT → 200 |
| B3 | Đổi thứ tự hai hàm bão hòa | Bước 3 | Thứ tự trong ô chọn đổi theo | |
| B4 | Tắt Weibull (chưa kênh nào dùng) | Bước 3 | Weibull biến mất khỏi ô chọn | |
| B5 | `USER` đặt một kênh dùng Logistic và lưu; `ADMIN` tắt Logistic | Bước 3, rồi Bước 4 | Bước 3: kênh đó vẫn hiện "Logistic (đã tắt)", không tự đổi ngầm; lưu lại với Logistic bị từ chối kèm thông báo. Bước 4: báo lỗi nêu tên kênh và hàm bị tắt, chặn xác nhận | Lưu Bước 3 → 400; `model-config` → 409 |
| B6 | Như B5, `USER` chọn Hill cho kênh đó và lưu | Bước 4 | Hết lỗi, xác nhận được | 200 |
| B7 | Đặt Weibull làm mặc định adstock (bật lại trước) | Bước 3 của dự án mới hoặc kênh chưa lưu | Mặc định là Weibull; kênh đã lưu giữ nguyên lựa chọn cũ | |
| B8 | Tắt hàm mặc định; tắt hàm cuối cùng còn bật của một nhóm; bỏ cờ mặc định mà không chọn hàm khác | Trang Hàm biến đổi | Bị chặn kèm lý do | 409 |
| B9 | Gán prior khác cho `alpha` của Geometric (tạo prior Beta(3, 3) trước) | Bước 4 của `QA admin` đã xác nhận trước đó | `config_hash` đổi, trạng thái quay về "chưa xác nhận"; spec có `param_priors.alpha` = Beta(3, 3) | `model-config` 200 |
| B10 | Gán prior Normal cho `alpha` | Form hàm | Lỗi dưới ô hoặc lỗi form, không lưu | 422 |
| B11 | Không | Mục "Có trong engine nhưng chưa có trong danh mục" | Trống (engine hiện chỉ có 4 hàm); gọi POST với `code` không có trong engine bị từ chối | 400 |

## C. Prior → Bước 3 và Bước 4

| ID | Thao tác | Kiểm tra | Mong đợi | API |
| --- | --- | --- | --- | --- |
| C1 | Không | Bước 3, khu prior ROI của một kênh, lựa chọn "Prior mặc định" | Trung vị 2,0, HDI 1,2–3,1 như trước khi có admin | |
| C2 | Sửa `roi.default` sang LogNormal có trung vị khoảng 3 | Bước 3 (tải lại), xem trước prior (trục thường và trục log) | Nhãn và đường của prior mặc định đổi theo giá trị mới | |
| C3 | Như C2 | Bước 4 | `config_hash` đổi, phải xác nhận lại; các kênh dùng prior mặc định mang giá trị mới | |
| C4 | Chuyển `roi.default` sang "Lưu trữ" | Bước 3 | Quay về hằng số dự phòng 2,0 (1,2–3,1); không lỗi | |
| C5 | Nhập CSV prior học được (`configs/priors/learned_priors_export.csv`) | Kết quả nhập; Bước 3 của kênh khớp tên, ngành có trong bảng | Báo số dòng tạo mới; lựa chọn "Học được từ dữ liệu ngành" bật, nhãn nêu ngành và kênh, giá trị khớp CSV | `import` → 200 |
| C6 | Nhập lại cùng tệp | Kết quả nhập | Tất cả là "cập nhật", không tạo trùng | |
| C7 | Nhập tệp thiếu cột hoặc có `sd_log` ≤ 0 | Hộp thoại nhập | Báo lỗi rõ, không nhập dòng nào | 422 |
| C8 | Không | Bước 3 của dự án có ngành không trong bảng | Lựa chọn học được bị vô hiệu kèm lý do nêu tên ngành | |
| C9 | Lưu trữ prior học được của một (ngành, kênh) | Bước 3 của kênh đó | Lựa chọn học được của kênh đó không còn (hoặc quay về tệp dự phòng nếu không còn prior học được nào đang dùng trong DB); ghi lại hành vi thực tế | |
| C10 | Tạo prior với tham số ngoài miền (Beta alpha = −1); tạo trùng `code` | Form prior | Lỗi ngay dưới ô; lưu bị từ chối | 422; 409 |
| C11 | Đổi phân phối của prior đang gán cho `alpha` sang Normal | Form prior | Bị từ chối, nêu prior đang được hàm dùng | 422 |
| C12 | Xóa prior đang gán cho hàm | Trang Prior | Bị chặn, gợi ý chuyển "Lưu trữ" | 409 |
| C13 | Prior trạng thái "Nháp" | Bước 3, Bước 4 | Không được dùng ở phía người dùng | |
| C14 | Tạo, sửa, xóa phân loại; xóa phân loại còn prior | Tab Phân loại | Tạo/sửa/xóa được; xóa phân loại còn prior bị chặn. Phía người dùng không đổi gì | 409 |

## D. Bộ lấy mẫu → Bước 4 và lần fit

| ID | Thao tác | Kiểm tra | Mong đợi | API |
| --- | --- | --- | --- | --- |
| D1 | Không | Bước 4, "Cài đặt sampler (nâng cao)" | 4 chuỗi, 1000/1000, target_accept 0,99 (bộ "Chuẩn") | |
| D2 | Sửa bộ mặc định: draws 1500 | Bước 4 | Hiện 1000/1500; `config_hash` đổi, phải xác nhận lại | |
| D3 | Đặt bộ "Nhanh" làm mặc định | Bước 4 | Hiện 2 chuỗi, 200/200, 0,9 | |
| D4 | Xóa bộ mặc định; bỏ cờ mặc định; chains = 9; target_accept = 1 | Trang Lấy mẫu | Bị chặn, lỗi dưới ô | 409; 422 |
| D5 | Với bộ "Nhanh" mặc định, `USER` xác nhận và fit (worker đang chạy) | Bước 4 tab Fit, rồi tab Chẩn đoán | Fit chạy với 2 chuỗi × 200 mẫu (thời gian ngắn); kết quả ghi đúng thông số sampler | |
| D6 | Sau khi sửa prior, hàm hoặc sampler ở các mục trên | Bước 5 (Báo cáo) và Bước 6 của lần fit đã xong trước đó | Kết quả cũ giữ nguyên, không đổi số | |

## E. Tổng quan và nhật ký

| ID | Thao tác | Kiểm tra | Mong đợi |
| --- | --- | --- | --- |
| E1 | Sau mỗi nhóm A–D | Trang Tổng quan admin | Số người dùng, admin, đang khóa, prior đang dùng và nháp, hàm đang bật, hàng đợi fit khớp với thực tế |
| E2 | Sau toàn bộ test | Trang Nhật ký, lọc từng loại | Mỗi thao tác ghi có một dòng: đúng hành động, người làm, giá trị trước và sau; thao tác bị chặn (409/422) không sinh dòng |

## F. Hồi quy luồng người dùng

| ID | Kiểm tra | Mong đợi |
| --- | --- | --- |
| F1 | `USER` chạy dự án mới từ Bước 1 tới Bước 6 với cấu hình mặc định của danh mục | Mọi bước như trước khi có admin; không có lỗi 500 trong log backend |
| F2 | Các trang chung: Tổng quan, Dự án (tạo, đổi tên, xóa), Tệp, Hoạt động, Cài đặt | Không đổi |
| F3 | Đăng ký tài khoản mới | Vai trò mặc định là `user`, không thấy nút Quản trị |

## G. Kiểm tra cuối mỗi nhóm

- Log backend không có lỗi 500.
- Console trình duyệt không có lỗi ngoài các mã 4xx đã mong đợi.

## Kết quả lần chạy 17/11/2026 (MMM_test)

Chạy bằng script HTTP (hai tài khoản thử `qa.admin@mmm.test`, `qa.user@mmm.test`, hai dự án thử: ngành Apparel và một ngành không có trong bảng), worker `MMM_ENGINE=fake`, cộng kiểm tra giao diện trên trình duyệt.

- **A–E qua API: 54/54 đạt.** C3 ban đầu ghi "không đạt" vì dự án Apparel dùng prior học được chứ không dùng prior mặc định; chạy lại trên dự án ngành khác thì đạt. A8 tốt hơn dự kiến: phiên đang mở của tài khoản bị khóa cũng bị 401 ở API người dùng.
- **Giao diện:** tài khoản thường không thấy "Quản trị" ở thanh bên (1280 px) lẫn menu di động (375 px); gõ `/admin/priors` hiện màn "không có quyền"; không tải trang nào của khu admin (bản dev chỉ tải `RequireAdmin.jsx`, vài dòng). Bước 3 hiện "(đã tắt)" cho hàm bị tắt; Bước 4 hiện thông báo nêu kênh và hàm bị tắt.
- **C9:** lưu trữ prior học được của một (ngành, kênh) khi danh mục còn prior học được khác thì kênh đó không còn lựa chọn học được (không quay về tệp CSV).
- **Chưa phủ:** D5 (fit thật với bộ "Nhanh"), Bước 5–6 của F1 (engine giả không sinh bảng báo cáo). Đã chạy bổ sung ngày 18/11, xem mục dưới.
- **Góp ý nhỏ, đã sửa sau lần chạy:** ô chọn Bước 3 nay ghi tên hàm "Logistic (đã tắt)" thay vì mã; lỗi 409 ở Bước 4 hiện thành cảnh báo "Cần chọn lại hàm biến đổi ở bước 3" kèm nút về Bước 3.
- Sau test, danh mục prior, hàm, bộ lấy mẫu và phân loại đã được trả về đúng ảnh chụp ban đầu.

## Kết quả lần chạy bổ sung 18/11/2026 (MMM_test, fit thật)

Worker với engine thật (PyMC), dự án thử Apparel (`QA admin`), tài khoản `qa.user@mmm.test`; bộ "Nhanh" được đặt làm mặc định qua `PUT /api/admin/sampler-profiles/2`.

- **D3 đạt:** `model-config` trả bộ `fast` (2 chuỗi, 200/200, 0,9), ước tính 8 phút.
- **D5 đạt:** fit #4 xong sau 68 giây, 0 divergence; log worker ghi "2 chains in 2 jobs", `models.config_json` lưu đúng bộ `fast`. Chẩn đoán không đạt (R-hat lớn nhất 1,60, ESS 3), đúng như mong đợi với 2 × 200 mẫu, nên fit được đánh dấu "chưa đáng tin". (Fit #3 bị dừng có chủ ý vì lỡ chạy với bộ "Chuẩn", 4 chuỗi.)
- **Bước 5 đạt:** `/api/fits/4` và các nhánh `summary`, `fit-vs-actual`, `decomposition`, `roi`, `response-curves` đều 200, có số liệu (doanh thu từ quảng cáo 18%, ROI tổng 1,6; Google Search "không đủ bằng chứng"). Trang Báo cáo hiện khung "Kết quả chưa đáng tin" và nhãn trên từng ô. `report/complete` trả 200.
- **Bước 6 đạt:** `optimize/defaults`, `optimize`, `simulate` (phân bổ hiện tại cho chênh lệch 0, P(tốt hơn) 0,5), lưu kịch bản 201, kịch bản không khớp ngân sách bị 400. Trên giao diện, với ràng buộc gợi ý, đề xuất +15,0% (HDI −9,6% đến +39,6%) và hiện cảnh báo "chưa đáng tin".
- **D6 đạt:** sau khi trả bộ "Chuẩn" về mặc định, `summary` và `roi` của fit #4 không đổi.
- Không có lỗi 500 trong log backend; console trình duyệt chỉ có 401 của trang đăng nhập trước khi đăng nhập.
- **Ghi chú:** fit "Nhanh" chưa hội tụ nên đường cong đáp ứng trung bình của Facebook lồi mạnh (độ dốc 25–30 ở mức gấp đôi chi tiêu). Nếu tối ưu không ràng buộc qua API, đề xuất dồn hết Google Shopping sang Facebook và doanh thu dự kiến tăng gấp đôi. API tối ưu không chặn fit chưa đáng tin; chỉ giao diện hiện cảnh báo, và ràng buộc mặc định giữ kết quả trong vùng hợp lý.
- Sau test: bộ "Chuẩn" là mặc định; dự án `QA admin` còn fit #3 (dừng), fit #4 và kịch bản "QA fit nhanh".

## H. Trả về trạng thái ban đầu

1. Bật lại mọi hàm, trả tên, thứ tự, mặc định (Geometric, Hill) và prior tham số như ảnh chụp.
2. `roi.default` về LogNormal trung vị 2,0 (1,2–3,1), trạng thái "Đang dùng"; xóa các prior thử đã tạo; trạng thái prior học được như ảnh chụp.
3. Bộ "Chuẩn" là mặc định với 4 chuỗi, 1000/1000, 0,99.
4. `USER` trở lại vai trò `user`, đang hoạt động.
5. So lại JSON với ảnh chụp ban đầu; `model-config` của dự án thử có lại `config_hash` ban đầu.
