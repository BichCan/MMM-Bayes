# Yêu cầu giao diện theo các thay đổi backend

Mỗi mục là một việc cho `webapp/` để khớp với backend. Ghi từ ngày 15/11/2026; thêm mục mới khi người dùng chốt thêm.

Trạng thái: **Chờ làm** (backend đã xong, giao diện chưa) · **Đề xuất** (chờ người dùng đồng ý, chưa sửa gì) · **Xong**.

| # | Việc | Bước | Trạng thái |
| --- | --- | --- | --- |
| G1 | Sự kiện lịch mặc định đều tắt | 3 | Xong |
| G2 | Nhãn nguồn prior ROI; ngành không có trong bảng | 3 | Xong |
| G3 | Cảnh báo kênh chi dưới 0,1% ở bước mapping | 1 | Xong |
| G4 | Xem trước prior: trục thường và trục log | 3 | Xong |
| G5 | Gộp ngày gai và sự kiện thành một phần | 3 | Xong |
| G6 | Thu gọn danh sách ngày gai, xem đủ trong hộp thoại | 3 | Xong |
| G7 | Bước 5 được đánh dấu xong khi bấm Tiếp tục; bỏ so sánh trong ngành | 5 | Xong |
| G8 | Bỏ khối sự kiện trong khoảng ở tối ưu ngân sách | 6 | Xong |
| G9 | Đổi tên dự án | Dự án | Xong |

## G1. Sự kiện lịch mặc định đều tắt

Backend: dự án mới có 6 sự kiện gợi ý (Black Friday; Thanksgiving – Cyber Monday; Christmas; Memorial Day; Labor Day; Quốc khánh Mỹ), **tất cả tắt**. Mô hình chỉ dùng sự kiện đang bật.

Giao diện:
- Không cần đổi logic: danh sách đã hiện đúng trạng thái `enabled` từ API.
- Thêm một dòng hướng dẫn trên danh sách: "Các sự kiện dưới đây là gợi ý và đang tắt. Bật sự kiện mà doanh nghiệp bạn có tham gia; sự kiện tắt không được đưa vào mô hình."
- Ở Bước 4 (xác nhận cấu hình), khi không có sự kiện nào bật, dòng "Sự kiện lịch" ghi rõ "Không có (chưa bật sự kiện nào)".

## G2. Nhãn nguồn prior ROI

Backend: `label` của prior nêu nguồn: "Học được từ ngành X (kênh): …", "Mặc định: … . lý do", "Tự nhập: …". Ngành của dự án không có trong bảng (Apparel, Beauty & Fitness, Home & Garden) thì không có prior học được; `learned_unavailable_reason` nêu tên ngành. Trường `is_other_industry` đã bỏ.

Giao diện (`TransformsSection.jsx`, `api/mocks/features.js`):
- Lựa chọn "Học được từ dữ liệu ngành" bị vô hiệu khi `prior_options.learned` là null, kèm lý do từ backend; không gọi là "khuyến nghị" trong trường hợp đó.
- Đổi chữ "Prior mặc định chung" thành "Prior mặc định".
- Mock: bỏ `is_other_industry`; ngành không có trong bảng trả `learned: null` kèm lý do.

## G3. Cảnh báo kênh chi ít ở bước mapping

Backend: `PUT /api/projects/{id}/mapping` và `GET /api/projects/{id}/dataset` trả thêm `low_spend_channels: [{name, column, share}]` (GET tính theo ánh xạ đã lưu, nên tải lại trang vẫn thấy cảnh báo), các kênh có chi dương nhưng dưới 0,1% tổng chi. Backend không tự xóa; khi fit, các kênh này vẫn bị loại.

Giao diện (trang ánh xạ cột):
- Khi ánh xạ đã lưu, mỗi kênh trong danh sách hiện cảnh báo ngay ở dòng của kênh trong bảng ánh xạ: "Chỉ chiếm 0,04% tổng chi (dưới 0,1%), quá nhỏ để mô hình ước lượng và sẽ bị bỏ khi huấn luyện."
- Không có nút riêng: người dùng tự quyết định bỏ kênh bằng nút ✕ ở cuối dòng như các kênh khác, rồi lưu lại.
- Không chặn sang bước sau; "Lưu & kiểm tra chất lượng" vẫn chuyển trang như cũ.
- Mock trả `low_spend_channels: []` ở cả GET và PUT.

## G4. Xem trước prior: trục thường và trục log

Backend: `prior-preview` trả thêm `view = {linear, log, summary}` và `reference_label` (dạng chi tiết ở `docs/system/api-spec.md`). `linear` và `log` mỗi cái có `x_min`, `x_max` và `curves.manual`, `curves.reference`; `summary` có `median`, `hdi_low`, `hdi_high` cho từng prior.

Giao diện (`Curves` trong `TransformsSection.jsx`):
- Mặc định trục thường; nút chuyển "Trục thường / Trục log".
- Vẽ từ `view.linear` hoặc `view.log` theo trục đang chọn; trục log dùng thang log cho trục x.
- Mỗi đường có vạch trung vị và dải HDI 94% từ `summary`.
- Chú thích đường tham chiếu dùng `reference_label` thay cho chữ cố định "Prior khi không nhập tay".

## G5. Gộp ngày gai và sự kiện (đã chốt 15/11)

### Hiện nay

Có hai cách đưa một ngày đặc biệt vào mô hình:
1. **Sự kiện lịch**: quy tắc lặp hằng năm, bật hoặc tắt.
2. **Ngày gai gán thành sự kiện**: backend tìm ngày doanh thu tăng ≥ 45% so với lân cận, người dùng quyết định từng ngày có phải sự kiện không và đặt tên.

Cả hai vào mô hình giống hệt nhau: mỗi tên sự kiện thành một cột 0/1, hệ số δ ~ Normal(0; 0,3) cộng vào phần nền. Vì vậy hai luồng là một khái niệm, chỉ khác cách nhập. Hai luồng còn có thể chồng nhau: một ngày gai được gán sự kiện, sau đó người dùng bật sự kiện lịch phủ đúng ngày đó, nên mô hình có hai cột gần như trùng nhau và không tách được hai hệ số.

### Luồng đề xuất

1. **Biểu đồ doanh thu** (giữ biểu đồ ngày gai hiện có): đánh dấu các ngày gai. Vùng của sự kiện đang bật được tô nền.
   - Gai nằm trong một sự kiện đang bật: chấm màu "được sự kiện X bao".
   - Gai không nằm trong sự kiện nào: chấm xám "dữ liệu bình thường".
2. **Một danh sách sự kiện duy nhất**: người dùng thêm, sửa, bật hoặc tắt sự kiện. Mỗi sự kiện có một trong hai kiểu:
   - Lặp hằng năm (quy tắc hiện có: ngày cố định, thứ thứ n của tháng, âm lịch).
   - Một lần: khoảng ngày cụ thể (ngày bắt đầu, số ngày), thay cho "gán gai thành sự kiện có tên".
3. **Bỏ quyết định từng gai.** Không còn nút "Là sự kiện / Không phải"; "Hoàn tất bước 3" không còn chặn vì gai chưa quyết định.
4. **Lối tắt**: bấm một gai xám trên biểu đồ để mở form "Thêm sự kiện một lần" đã điền sẵn ngày đó. Không bắt buộc dùng.
5. **Vào mô hình**: mỗi sự kiện đang bật là một cột 0/1. Gai ngoài mọi sự kiện là dữ liệu bình thường; nhiễu Student-t giảm ảnh hưởng của nó.
6. Đổi chế độ doanh thu giữ nguyên, không thuộc phần này.

### Phía backend kèm theo (đã làm 15/11)

- Thêm kiểu quy tắc `once` (`start_date`, `duration_days`) cho `calendar_events`.
- Bỏ quyết định cho gai: endpoint `decide` chỉ còn dùng cho đổi chế độ; `complete` không còn kiểm gai; `build_spec` không còn đọc `events` từ gai.
- `anomalies` trả thêm cho mỗi gai tên sự kiện đang bật bao nó (đã có trường `calendar_event`).
- Cập nhật `docs/system/api-spec.md`, và schema DB nếu phải thêm cột.

### Người dùng đã chốt (15/11)

1. Cờ sự kiện phủ **mọi ngày** của sự kiện, kể cả năm không có gai.
2. Dự án cũ: **để nguyên**, không chuyển đổi (người dùng sẽ xóa dự án cũ). Quyết định gai cũ trong DB bị bỏ qua khi fit.

### Giao diện (đã làm 15/11)

- `SpikesSection.jsx`: biểu đồ tô nền khoảng ngày của sự kiện đang bật (tính ở client trong `eventDates.js`; âm lịch không tô). Gai có `calendar_event` chấm màu nhấn, tooltip "Thuộc sự kiện X"; gai còn lại chấm xám, tooltip "Dữ liệu bình thường (không thuộc sự kiện nào)". Bỏ quyết định từng gai; bảng gai chỉ hiện thông tin và cột "Xử lý trong mô hình". Thêm dòng giải thích.
- Lối tắt: bấm chấm xám (hoặc nút "Thêm sự kiện một lần" ở dòng gai) mở form sự kiện một lần điền sẵn ngày đó, 1 ngày.
- `CalendarSection.jsx`: một danh sách "Sự kiện"; form có kiểu "Lặp hằng năm" hoặc "Một lần" (ngày bắt đầu, số ngày).
- `FeaturesPage.jsx`: "Tiếp tục" không còn chặn vì gai. `ConfirmTab.jsx` bỏ tham chiếu mục `events`.
- Mock: gai không còn `decision`; `decide` cho spike trả 400; `complete` không chặn; rule `once` trong validate/describe/preview; cấu hình mô hình không còn mục "Sự kiện đã gán".

## G6. Thu gọn danh sách ngày gai (15/11, Xong)

Bảng ngày gai ở bước 3 chỉ hiện 5 ngày đầu. Nút "Xem chi tiết" mở hộp thoại liệt kê tất cả ngày gai (cùng cột, vẫn có nút "Thêm sự kiện một lần"; bấm nút đó thì hộp thoại đóng và mở form sự kiện). Đóng bằng nút Đóng, phím Esc hoặc bấm ra ngoài.

## G7. Bước 5: đánh dấu xong, bỏ so sánh trong ngành (15/11, Xong)

- Trước đây nút "Tiếp tục: Tối ưu ngân sách" chỉ là liên kết; không chỗ nào đặt bước `reporting` thành xong nên thanh bên không có dấu hoàn thành. Nay nút gọi `POST /api/projects/{id}/report/complete` (409 nếu chưa có lần fit hoàn tất) rồi mới chuyển trang; lỗi hiện ngay dưới nút.
- Bỏ tab "So sánh trong ngành" (`CompareTab.jsx`), endpoint `peer-comparison` và dữ liệu giả của nó. Trang Báo cáo chỉ còn kết quả doanh nghiệp.

## G8. Bước 6: bỏ khối sự kiện trong khoảng (15/11, Xong)

Bỏ danh sách "Sự kiện trong khoảng này" và form thêm sự kiện ở cột tham số. Sự kiện tương lai vốn không đổi phân bổ đề xuất. Các endpoint `/optimize/events` của backend vẫn còn nhưng giao diện không gọi nữa.

## G9. Đổi tên dự án (15/11, Xong)

Trang Dự án: cột Thao tác có nút bút chì cạnh nút xóa, mở hộp thoại "Đổi tên dự án" (Lưu/Hủy, lỗi hiện dưới ô). Gọi `PUT /api/projects/{id}` (`projectsApi.update`), sau khi lưu `emit("project")` và tải lại danh sách. Đồng thời bỏ `optimizeApi.events` (endpoint `future-events` đã bỏ ở backend).
