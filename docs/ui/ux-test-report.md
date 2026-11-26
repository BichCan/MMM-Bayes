# Báo cáo kiểm thử UX & luồng nghiệp vụ — web app MMM Lab

- Ngày kiểm thử: 13/11/2026 · nhánh `prior-learning` · vai trò: tester kiêm BA
- Phạm vi: `webapp/` (React 18 + Vite + Tailwind). Đợt kiểm thử không sửa code. **Đợt sửa lỗi (14/11/2026) nằm ở mục 6**; chưa commit.

## 0. Cách kiểm thử và giới hạn

| Hạng mục | Cách làm | Ghi chú |
|---|---|---|
| Luồng sau đăng nhập (dự án → upload → chất lượng → đặc trưng → fit → báo cáo → tối ưu, Tệp, Hoạt động, Cài đặt) | Chạy app thật ở **chế độ mock** (`npm run dev:mock`, cấu hình `web-mock`), thao tác trên trình duyệt ở 1440×900, 1024×768, 768×1024, 375×812 | Không có tài khoản seed: `scripts/seed_data.py` rỗng, và tôi không tự tạo tài khoản trên backend thật. Vì vậy **chưa kiểm thử được phần nối API thật sau đăng nhập** |
| Backend thật (`api` + `web`), đợt 1 | Chỉ kiểm phần chưa đăng nhập: `/api/auth/me` 401 → chuyển về đăng nhập, đăng nhập sai, backend tắt | Backend khởi động được |
| Backend thật, đợt 2 (sau khi người dùng cấp tài khoản) | Đăng nhập trên localhost, chạy lại luồng Bước 1 → 4 với một dự án thử mới, Bước 5 → 6 trên dự án có sẵn đã fit, đối chiếu phản hồi API với giao diện và `docs/system/api-spec.md` | Kết quả ở **mục 5**. Worker chạy với `MMM_ENGINE=fake`; không chạy fit thật để không tranh CPU. Khung Browser bị ẩn trong đợt này nên chỉ đọc DOM và request, không chụp màn hình |
| Code | Đọc toàn bộ trang chính trong `webapp/src/pages/`, layout, `api/client.js`, đối chiếu vài route ở `src/api/` | |

Nhãn dùng trong báo cáo:

- **[KC-mock]** đã kiểm chứng trên app đang chạy ở chế độ mock.
- **[KC-thật]** đã kiểm chứng với backend thật.
- **[Code]** chỉ suy ra từ code, chưa thấy trên app chạy.

Nhãn ở mục 2 phản ánh đợt 1. Trạng thái sau khi kiểm lại với backend thật nằm ở bảng 5.2.

Những chỗ bất thường do dữ liệu mock (ví dụ "Lần fit đang chạy 0" nhưng vẫn hiện "Retail MMM · 62%", đường dẫn `C:UsersAdminDownloadsMMMdata` mất dấu `\`, "phiên bản mô hình: chưa có mô hình nền") không tính là phát hiện.

Tài liệu nghiệp vụ để đối chiếu gần như không có: `docs/pipeline.md`, `docs/architecture.md`, `docs/user-guide.md` đều rỗng; chỉ có `docs/system/api-spec.md`. Luồng "mong muốn" trong báo cáo này lấy từ mô tả nhiệm vụ và từ chính giao diện.

Console: không có lỗi; chỉ có 2 cảnh báo future-flag của React Router v7. Request lỗi: không có ở mock; ở backend thật chỉ có 401 đúng như mong đợi.

## 1. Luồng nghiệp vụ thực tế đã quan sát

```mermaid
flowchart TD
  L[Đăng nhập / Đăng ký] --> O[Tổng quan]
  O --> P[Dự án: tạo bằng form trên đầu danh sách]
  P --> S1[Bước 1 · Tải dữ liệu & ánh xạ]
  S1 -->|"Lưu hồ sơ doanh nghiệp (panel trái) + chọn/tải CSV + Lưu & kiểm tra chất lượng"| S2[Bước 2 · Chất lượng dữ liệu]
  S2 -->|"Chỉ chặn khi còn lỗi cấu trúc; giá trị thiếu và ngoại lai không chặn"| S3[Bước 3 · Tạo đặc trưng]
  S3 -->|"Chỉ chặn khi còn ngày gai chưa quyết định; cấu hình adstock chưa lưu không chặn"| S4[Bước 4 · Huấn luyện]
  S4 --> C[Tab Xác nhận cấu hình] --> F[Tab Theo dõi fit] --> D[Tab Chẩn đoán]
  D -->|"Đạt, hoặc bấm Vẫn xem"| S5[Bước 5 · Báo cáo: Kết quả / So sánh trong ngành]
  S5 -. "không có nút Tiếp tục; phải bấm sidebar" .-> S6[Bước 6 · Tối ưu ngân sách]
  S6 --> R[Tính đề xuất] --> M[Chỉnh tay / Tính lại] --> K[Lưu kịch bản / Xuất CSV]
  SB[Sidebar: mọi bước đều bấm được bất kỳ lúc nào] -.-> S2 & S3 & S4 & S5 & S6
```

Nhận xét chung về luồng:

- Bước 1 → 4 có nút "Tiếp tục" ở cuối trang và có điều kiện chặn; bước 5 → 6 thì không có.
- Sidebar cho nhảy tới mọi bước. Trang đích tự hiện trạng thái khóa có nút quay lại (làm tốt), nhưng dấu ✓ trên sidebar không phản ánh tiến độ thật (xem F-06).
- Ba kiểu lưu cùng tồn tại: lưu bằng nút (hồ sơ, ánh xạ, đổi chế độ, adstock), tự lưu khi đổi lựa chọn (ngày gai), và áp dụng ngay không hỏi (xử lý lỗi cấu trúc). Người dùng khó đoán lúc nào dữ liệu đã được ghi.

## 2. Danh sách phát hiện

Mức độ: **Nghiêm trọng** / **Cao** / **Trung bình** / **Thấp**. Loại: lỗi chức năng / luồng nghiệp vụ / UI-UX / accessibility.

### Nghiêm trọng

**F-01 · Bước 6 — Dấu chấm thập phân làm số tiền tăng 10 lần** · lỗi chức năng · [KC-mock]
- Mô tả: mọi ô tiền ở trang Tối ưu coi "." là dấu phân cách nghìn và xóa đi. Gõ `52127.5` thì hệ thống hiểu là `521.275`. Áp dụng cho ngân sách, ràng buộc tối thiểu/tối đa và cột "Chỉnh tay". Ô nhập lại hiển thị số trần không có dấu phân cách, nên người dùng dễ gõ kiểu `1500.5`.
- Tái hiện: Bước 6 → ô "Tổng ngân sách" gõ `52127.5` → cảnh báo hiện "ngân sách (521.275)".
- Hướng giải quyết: một hàm parse dùng chung theo định dạng số trong Cài đặt; từ chối chuỗi mơ hồ thay vì đoán; định dạng lại ô khi rời tiêu điểm (`52.127`); báo lỗi ngay tại ô.
- File: `webapp/src/pages/optimize/OptimizePage.jsx:14`, `:94`, `:151-153`, `:328`.

**F-02 · Trang Tệp dữ liệu — Tải tệp gửi sai nội dung lên backend** · lỗi chức năng · [Code]
- Mô tả: vùng kéo thả ở trang Tệp gửi JSON `{ name, size_bytes }` thay vì nội dung tệp, và không gửi `name` trên query. Backend `POST /api/files` đọc thân request là tệp thô và lấy tên từ `?name=`. Bước 1 (`SourceCard`) thì gửi đúng. Ở mock không thấy lỗi vì mock chỉ ghi tên và kích thước.
- Tái hiện (cần backend thật + tài khoản): Tệp dữ liệu → Chọn tệp → kiểm tra request và tệp được lưu.
- Hướng giải quyết: gọi giống Bước 1 `filesApi.upload({ query: { name: file.name }, body: file })`; thêm kiểm tra đuôi `.csv` và dung lượng trước khi gửi.
- File: `webapp/src/pages/FilesPage.jsx:23` (so với `webapp/src/pages/upload/SourceCard.jsx:35`, `webapp/src/api/files.js:20`, `src/api/datasets.py:15-17`).

### Cao

**F-03 · Bước 6 — Kịch bản lưu sai số liệu** · lỗi chức năng · [KC-mock]
- Mô tả: nút "Lưu kịch bản" không kiểm tra tổng chỉnh tay có khớp ngân sách không, và nếu chưa bấm "Tính lại" thì doanh thu dự kiến được lưu là của phương án *đề xuất*, không phải của phương án chỉnh tay.
- Tái hiện: tính đề xuất với ngân sách 52.127 → sửa Google Search thành 30000 (vượt 13.345) → đặt tên → Lưu. Kịch bản hiện "ngân sách 52.127 · doanh thu dự kiến 94.252", trong khi phân bổ thực là 65.472.
- Hướng giải quyết: chỉ cho lưu khi tổng khớp và đã tính lại; hoặc lưu kèm cờ "chưa tính lại" và tổng thực tế. Khi sửa ô chỉnh tay, làm mờ các thẻ kết quả cho tới khi tính lại.
- File: `OptimizePage.jsx:276-283`, `:362`.

**F-04 · Bước 5, 6 — Dòng "Số liệu minh hoạ từ bản giả lập" viết cứng** · lỗi chức năng · [Code]
- Mô tả: câu này luôn hiện ở cuối báo cáo và trang tối ưu, kể cả khi dữ liệu đến từ backend thật. Nút "Xuất báo cáo" luôn trả lời "chưa có ở bản giả lập" và không có `try/catch`.
- Hướng giải quyết: chỉ hiện khi `apiMockMode === "on"`; với xuất báo cáo, đọc `available` từ phản hồi và báo "chưa hỗ trợ" trung tính; bọc lỗi.
- File: `webapp/src/pages/report/ResultsTab.jsx:263`, `OptimizePage.jsx:450`, `webapp/src/pages/report/ReportPage.jsx:33-37`.

**F-05 · Bước 3 — Cấu hình adstock/bão hòa/prior chưa lưu bị mất im lặng** · luồng nghiệp vụ · [KC-mock]
- Mô tả: nút "Tiếp tục: Huấn luyện mô hình" chỉ xét ngày gai. Thay đổi trong bảng "Adstock & bão hòa" chưa bấm "Lưu cấu hình" sẽ mất khi sang bước 4.
- Tái hiện: đổi Google Search sang Weibull, lag 999, không lưu → Tiếp tục → tab Xác nhận vẫn ghi "Geometric · lag 7".
- Hướng giải quyết: khi còn thay đổi chưa lưu thì chặn nút Tiếp tục hoặc tự lưu trước khi chuyển; thêm cảnh báo rời trang cho mọi form có trạng thái "chưa lưu" (hồ sơ, ánh xạ, đổi chế độ, adstock, cài đặt).
- File: `webapp/src/pages/features/FeaturesPage.jsx:25-26`, `:58`; `webapp/src/pages/features/TransformsSection.jsx:149`, `:253`.

**F-06 · Sidebar dự án — Dấu ✓ "đã xong" tính theo vị trí trang, không theo tiến độ** · luồng nghiệp vụ · [KC-mock]
- Mô tả: bước nào đứng trước trang đang mở đều được tick xanh. Mở Bước 6 của một dự án nháp chưa có dữ liệu thì bước 1–5 đều tick ✓. Ngược lại, quay về Bước 1 của dự án đã fit xong thì bước 2–6 mất tick.
- Tái hiện: Dự án → "Dự án mới" (nháp) → bấm "Tối ưu ngân sách" trên sidebar.
- Hướng giải quyết: backend trả trạng thái từng bước (xong / đang làm / bị khóa / cần làm lại) trong `GET /api/projects/{id}`; sidebar hiển thị theo đó, bước bị khóa có biểu tượng khóa và lý do.
- File: `webapp/src/components/layout/Nav.jsx:83`.

**F-07 · Bước 2 — Bảng sửa dữ liệu nhận chữ và đóng mất thay đổi không hỏi** · lỗi chức năng · [KC-mock]
- Mô tả: gõ `abc` vào ô doanh thu vẫn được tính là "1 thay đổi" và bật nút Lưu. Bấm Esc, ✕ hoặc Hủy khi còn thay đổi chưa lưu thì hộp thoại đóng luôn. Chọn dòng rồi sang trang khác thì "Điền nhanh" chỉ tác động lên dòng của trang hiện tại dù bộ đếm vẫn tính cả dòng cũ. [Code]
- Hướng giải quyết: kiểm tra số ngay khi rời ô (viền đỏ, không tính là thay đổi); hỏi xác nhận khi đóng mà còn thay đổi; xóa lựa chọn khi đổi trang hoặc ghi rõ phạm vi.
- File: `webapp/src/pages/quality/DataEditor.jsx:57`, `:67-76`, `:80-88`, `:133`, `:256`.

**F-08 · Bước 2 — Cho đi tiếp khi giá trị thiếu và ngoại lai chưa xử lý** · luồng nghiệp vụ · [KC-mock; backend thật chưa xác nhận]
- Mô tả: chỉ lỗi cấu trúc mới chặn. Tôi sang được Bước 3 khi 4 mục giá trị thiếu còn "Chưa" (trong đó có 4 ngày thiếu cả dòng), dù chính trang ghi "ngày bị xóa… phải điền lại trước khi fit". Tab Xác nhận ở Bước 4 cũng không nhắc lại cảnh báo dữ liệu nào.
- Hướng giải quyết: quyết định rõ quy tắc. Nếu thiếu ngày là chặn thì thêm vào điều kiện khóa; nếu không chặn thì bắt người dùng xác nhận "giữ trống" và liệt kê các cảnh báo còn mở ở tab Xác nhận cấu hình.
- File: `webapp/src/pages/quality/QualityPage.jsx:30`, `:74-80`; `webapp/src/pages/model/ConfirmTab.jsx:112`.

**F-09 · Bước 5 — Bộ lọc "Giai đoạn" viết cứng 2024/2025** · lỗi chức năng · [Code]
- Mô tả: danh sách giai đoạn lấy từ file mock, khoảng ngày cũng viết cứng. Dữ liệu năm khác sẽ có lựa chọn sai hoặc rỗng.
- Hướng giải quyết: backend trả khoảng ngày của lần fit trong `GET /api/fits/{id}`; frontend sinh lựa chọn theo năm/quý và thêm khoảng tùy chọn.
- File: `ReportPage.jsx:6`, `:51`; `webapp/src/api/report.js:12-15`.

**F-10 · Toàn app — Hết phiên hoặc backend tắt không được báo rõ** · lỗi chức năng · [KC-thật một phần]
- Mô tả: khi backend tắt, `/api/auth/me` trả 500 qua proxy và người dùng bị đưa về trang đăng nhập mà không có thông báo nào [KC-thật]. Lớp gọi API không xử lý 401 tập trung, nên hết phiên giữa chừng thì từng khối hiện lỗi riêng, không chuyển về đăng nhập [Code]. Chuyển hướng sau đăng nhập chỉ giữ đường dẫn, mất `?tab=…` [KC-thật].
- Hướng giải quyết: phân biệt 401 với lỗi mạng trong `AuthProvider` (lỗi mạng → màn "Không kết nối được máy chủ" có nút thử lại); bắt 401 trong `request()` để xóa user và về đăng nhập kèm thông báo "Phiên đã hết hạn"; lưu `pathname + search`.
- File: `webapp/src/auth/AuthContext.jsx:11-17`, `:46`; `webapp/src/api/client.js:35-45`.

**F-11 · Bước 6 — Kết quả và kịch bản đã lưu biến mất khi quay lại trang** · luồng nghiệp vụ · [KC-mock]
- Mô tả: rời trang rồi quay lại thì đề xuất mất, danh sách "Kịch bản đã lưu" cũng không hiện vì nó nằm trong khối chỉ vẽ sau khi tính. Kịch bản đã lưu chỉ xuất được CSV: không mở lại, so sánh, đổi tên hay xóa được.
- Hướng giải quyết: luôn hiện "Kịch bản đã lưu" ngay khi vào trang; thêm "Mở lại" (nạp tham số và phân bổ), "Xóa", và bảng so sánh 2–3 kịch bản; giữ tham số gần nhất.
- File: `OptimizePage.jsx:366`, `:371-409`, `:415-449`.

**F-12 · Bước 5 — "ROI" thực chất là ROAS, kết luận "Có lãi" bỏ qua biên lợi nhuận** · luồng nghiệp vụ · [KC-mock]
- Mô tả: báo cáo định nghĩa ROI = doanh thu tăng thêm ÷ chi tiêu và kết luận "✓ Có lãi" khi lớn hơn 1. Doanh thu chưa trừ giá vốn, nên ROAS 1,2 vẫn có thể lỗ. Lời khuyên "Chi thêm vẫn có lãi" và mốc "hòa vốn = 1" dễ dẫn tới quyết định ngân sách sai. Các ngưỡng diễn giải lại nằm cứng ở frontend.
- Hướng giải quyết: đổi nhãn thành ROAS, hoặc thêm trường biên lợi nhuận gộp trong hồ sơ doanh nghiệp để tính mốc hòa vốn thật (1 ÷ biên); đưa quy tắc kết luận về backend.
- File: `ResultsTab.jsx:35`, `:114-120`, `:128`, `:167`.

### Trung bình

**F-13 · Bố cục — Hỏng ở 1024px, điều hướng chiếm hết màn hình ở mobile/tablet** · UI-UX · [KC-mock]
- Mô tả: ở 1024px tại Bước 1, panel "Hồ sơ doanh nghiệp" chiếm một hàng riêng rộng 300px, bên phải trống, nội dung chính bị đẩy xuống dưới. Ở 375px toàn bộ sidebar và panel hồ sơ xếp trên nội dung: tiêu đề trang bắt đầu ở 1.369px (khoảng 1,7 màn hình), trang nào cũng phải cuộn qua menu. Ở 768px tiêu đề báo cáo ở 699px. Sidebar không dính khi cuộn, nên ở trang dài ô trạng thái worker trôi xuống đáy trang. Không có tràn ngang.
- Hướng giải quyết: dưới 1024px thu sidebar thành thanh trên có nút mở menu; stepper dự án thành hàng ngang cuộn được; hồ sơ doanh nghiệp thành khối thu gọn trong nội dung; trên desktop cho sidebar `position: sticky`.
- File: `webapp/src/components/layout/AppShell.jsx:12-21`, `webapp/src/components/layout/Nav.jsx:129-139`.

**F-14 · Biểu đồ — Khó đọc số liệu** · UI-UX · [KC-mock]
- Mô tả:
  - Chữ trên trục co theo chiều rộng SVG: đo được khoảng 2,9px ở mobile, 7px ở tablet, dưới 9px ở 1440px.
  - "Phân rã doanh thu" không có tooltip. Các lớp kênh rất mỏng trên nền lớn nên không đọc được đóng góp từng kênh. Bảng thay thế chỉ có tổng cả giai đoạn.
  - "Đường phản hồi" không có vạch số trên cả hai trục, không biết mức chi hiện tại là bao nhiêu. Tiếp tuyến bị cắt ở 0 làm sai độ dốc khi chạm trục. [Code]
  - Biểu đồ khoảng ROI cố định trục 0–4, giá trị lớn hơn bị cắt không báo [Code]; khối ROI biên không có nhãn trục.
  - Tooltip của "Doanh thu thật và dự đoán" và phần giải thích từng dòng ROI chỉ dùng được bằng chuột.
  - Biểu đồ ngày gai ở Bước 3 không có đơn vị, không có tooltip, doanh thu âm bị cắt về 0.
- Hướng giải quyết: vẽ nhãn bằng HTML hoặc đặt cỡ chữ theo pixel thực; thêm tooltip theo tuần cho phân rã và chế độ xem 100% hoặc chỉ các kênh; thêm vạch và đơn vị cho đường phản hồi; trục ROI tự co giãn có đánh dấu khi cắt; cân nhắc dùng một thư viện biểu đồ thay cho SVG tự vẽ.
- File: `webapp/src/pages/report/charts.jsx:16-72`, `:77-112`, `:115-133`, `:136-168`; `webapp/src/pages/features/SpikesSection.jsx:21-65`.

**F-15 · Bước 6 — Bảng "Chi tiết và chỉnh tay" vỡ cột ở 1440px** · UI-UX · [KC-mock]
- Mô tả: bảng phải cuộn ngang; cột "Ghi chú" chỉ còn khoảng 30px, mỗi từ một dòng, dòng Tổng cao gấp nhiều lần. Khi cuộn xuống, cột tham số bên trái hết nội dung và để lại một dải trống lớn.
- Hướng giải quyết: đưa ghi chú xuống dòng phụ dưới tên kênh; bỏ đơn vị lặp lại trong từng ô; đặt `min-width` cho cột ghi chú; cho cột tham số dính khi cuộn hoặc chuyển tham số lên trên thành khối thu gọn.
- File: `OptimizePage.jsx:313-346`, `:426-430`.

**F-16 · Bước 6 — Nút tính nằm dưới đáy cột, kết quả không được đưa vào tầm nhìn** · UI-UX · [KC-mock]
- Mô tả: "Tính phân bổ đề xuất" nằm cuối cột tham số dài, ngoài màn hình ở 900px, trong khi hướng dẫn bên phải bảo bấm nút đó. Sau khi bấm, kết quả hiện ở phía trên vùng đang xem. Đổi tham số sau khi đã có kết quả thì kết quả cũ vẫn hiện như còn hiệu lực. Đặt "Đến ngày" trước "Từ ngày" thì nút bị khóa mà không nói lý do.
- Hướng giải quyết: nút dính ở đáy cột tham số; sau khi tính, cuộn và chuyển tiêu điểm tới tiêu đề kết quả; khi tham số khác lần tính gần nhất, gắn nhãn "Kết quả theo tham số cũ"; báo lỗi khoảng ngày tại chỗ.
- File: `OptimizePage.jsx:32`, `:141`, `:428`, `:438-443`.

**F-17 · Định dạng số và ngày không nhất quán** · UI-UX · [KC-mock]
- Mô tả: ô tiền hiển thị `52127` trong khi nhãn bên cạnh ghi `52.127`; bảng sửa dữ liệu ghi `1598,61` còn trang ngoài ghi `1.748,63`; ô ngày của trình duyệt hiện `mm/dd/yyyy` cạnh chú thích `dd/mm/yyyy`; lịch sử fit ghi `15:51 13-11`; nhật ký ở Tổng quan chỉ có giờ. Tùy chọn "Định dạng số" trong Cài đặt được lưu nhưng không nơi nào dùng. [Code]
- Hướng giải quyết: một module định dạng duy nhất đọc tùy chọn người dùng; ô tiền có phân cách nghìn; bỏ tùy chọn nếu chưa hỗ trợ.
- File: `webapp/src/lib/format.js:30-32`, `:60-62`; `DataEditor.jsx:14`; `webapp/src/pages/SettingsPage.jsx:136-141`; `OptimizePage.jsx:97-98`.

**F-18 · Bước 1 — Bộ đếm và trạng thái ánh xạ báo "đủ" khi cột sai** · UI-UX · [KC-mock]
- Mô tả: gán cột `notes` (chữ) cho Ngày và gán Doanh thu trùng cột với kênh Google Search, tiêu đề vẫn ghi "3 / 3 vai trò bắt buộc đã gán" và khối "Thành phần khả dụng" vẫn "✓ Bật". Nút "Lưu & kiểm tra chất lượng" vẫn bấm được; server chỉ trả về lỗi đầu tiên, hiện ở cuối trang, xa dòng bị lỗi. Khi chưa lưu hồ sơ, lời nhắc "panel trái" nằm ở cuối trang trong khi panel đã trôi khỏi màn hình.
- Hướng giải quyết: đếm theo dòng hợp lệ; khóa nút khi còn dòng ✕ và liệt kê lý do cạnh nút; cuộn tới dòng lỗi đầu tiên; lời nhắc hồ sơ có liên kết nhảy tới form.
- File: `webapp/src/pages/upload/MappingTable.jsx:52`, `:78`; `webapp/src/pages/upload/UploadPage.jsx:35-46`, `:103-117`.

**F-19 · Trạng thái trên khung trang không được làm mới** · lỗi chức năng · [KC-mock; cơ chế xác nhận qua code]
- Mô tả: sau khi lưu hồ sơ, sidebar vẫn ghi "Chưa có hồ sơ doanh nghiệp" cho tới khi đổi trang. Ô "Worker nền" chỉ tải một lần, nên đang fit vẫn ghi "không có lần fit nào". Nhãn trạng thái dự án trên thanh trên vẫn "Nháp" trong lúc fit. Mỗi lần đổi bước, sidebar và breadcrumb nháy khung chờ và hiện `#4` thay cho tên dự án.
- Hướng giải quyết: đưa dữ liệu dự án và worker vào một context/cache dùng chung (ví dụ TanStack Query) để các trang cập nhật lẫn nhau; hỏi lại trạng thái worker định kỳ khi có fit đang chạy; giữ dữ liệu cũ khi chuyển bước.
- File: `Nav.jsx:50`, `:102-124`; `webapp/src/hooks/useApi.js:7-34`; `UploadPage.jsx:128`.

**F-20 · Lỗi nhập liệu hiển thị như lỗi hệ thống** · UI-UX · [KC-mock]
- Mô tả: bấm "Lưu hồ sơ" khi còn trống thì hiện khối nền đen chữ monospace kèm nút "Sao chép lỗi", không ô nào được đánh dấu. Form tạo dự án và form đăng nhập không đưa tiêu điểm tới ô lỗi; đăng nhập chỉ tô đỏ ô mật khẩu khi cả hai ô trống.
- Hướng giải quyết: tách hai kiểu: lỗi nhập liệu hiện ngay dưới từng ô (`aria-invalid`, `aria-describedby`) và chuyển tiêu điểm tới ô đầu tiên; khối `ErrorState` chỉ dùng cho lỗi tải dữ liệu hoặc lỗi máy chủ.
- File: `webapp/src/components/layout/CompanyProfile.jsx:61-75`, `:169`; `webapp/src/components/ui/AsyncState.jsx:35-69`; `webapp/src/pages/auth/LoginPage.jsx:29-31`, `:69`.

**F-21 · Bước 3 — Quyết định ngày gai có thể chưa được lưu mà không ai biết** · luồng nghiệp vụ · [KC-mock]
- Mô tả: chọn "Sự kiện: Khuyến mãi" thì ô "Tên sự kiện" hiện ra nhưng không ghi là bắt buộc; chưa có tên thì lựa chọn không được lưu và không có thông báo. Cùng một khối, "đổi chế độ" lại phải bấm "Lưu lựa chọn", còn ngày gai tự lưu. Nếu có từ hai mốc đổi chế độ, các nút radio dùng chung `name="regime"` nên sẽ ảnh hưởng lẫn nhau. [Code]
- Hướng giải quyết: ghi "Nhập tên để lưu" cạnh ô và hiện "Đã lưu ✓" sau khi ghi; thống nhất một kiểu lưu cho cả trang; đặt `name` theo `regime.id`.
- File: `SpikesSection.jsx:97`, `:159-173`, `:196`, `:211`.

**F-22 · Thao tác phá hủy không có bước xác nhận** · UI-UX · [KC-mock cho mục đầu; còn lại Code]
- Mô tả: "Xóa, giữ dòng đầu" (Bước 2) chạy ngay khi bấm, không có thông báo kết quả. Tương tự với "Xóa dòng" ngoại lai, "Dừng fit" (mất tiến độ nhiều phút), "Khôi phục mặc định" ở Bước 3. Trong hàng lỗi cấu trúc, nút đỏ nổi bật hơn lựa chọn an toàn "Cộng gộp", còn "Sửa" lại mang kiểu nút chính. Dữ liệu có lịch sử hoàn tác, nhưng "Dừng fit" thì không.
- Hướng giải quyết: xác nhận cho "Dừng fit" và "Khôi phục mặc định"; các thao tác có hoàn tác thì hiện thông báo kèm nút "Hoàn tác" ngay sau khi bấm; nút khuyến nghị là nút chính, nút xóa dùng kiểu viền.
- File: `webapp/src/pages/quality/QualitySections.jsx:90-96`, `:333`; `webapp/src/pages/model/FitTab.jsx:74`; `TransformsSection.jsx:252`.

**F-23 · Bước 4 — Vài ngõ cụt** · luồng nghiệp vụ · [Code; ô thông báo KC-mock]
- Mô tả:
  - "Cài đặt sampler (nâng cao)" chỉ để đọc, nhưng lỗi nhóm sampler lại dẫn tới "Xem cài đặt sampler →" như thể sửa được.
  - "Chỉnh cấu hình" và "Fit lại" cùng trỏ một chỗ (ở thẻ Đã dừng và thẻ Lỗi).
  - Ô "Thông báo trên trình duyệt" được tick sẵn theo Cài đặt, nhưng quyền thông báo chỉ được xin khi người dùng tự bấm ô. Người chưa cấp quyền sẽ không nhận được gì dù ô đang tick.
  - Liên kết "Sửa ở bước 3 · Adstock & bão hòa →" đưa về đầu trang Bước 3, không tới đúng mục.
  - Phải bấm "Xác nhận cấu hình" rồi mới bấm "Bắt đầu fit": hai lần bấm liên tiếp cho một ý định.
- Hướng giải quyết: cho sửa sampler hoặc đổi nhãn thành "Thông số sampler" và hướng dẫn rõ nơi thay đổi; gộp hai nút trùng; xin quyền khi vào tab nếu ô đang bật và hiện trạng thái "trình duyệt đang chặn thông báo"; thêm `#spikes` / `#events` / `#transforms` vào liên kết; gộp thành một nút "Xác nhận và bắt đầu fit" có hộp tóm tắt.
- File: `ConfirmTab.jsx:32`, `:99-106`, `:116-123`; `FitTab.jsx:103-104`, `:141`, `:164-165`; `webapp/src/pages/model/ModelPage.jsx:41-43`, `:89-92`.

**F-24 · Đăng nhập / Đăng ký — Nhiều thành phần chỉ có vỏ** · UI-UX · [KC-mock; thông báo lỗi đăng nhập KC-thật]
- Mô tả:
  - Không kiểm tra định dạng email ở đăng nhập và đăng ký (trang Quên mật khẩu thì có).
  - "Ghi nhớ đăng nhập" không có tác dụng; nút Google chỉ hiện ghi chú "chưa kết nối" và có ô vuông nét đứt thay cho logo; "Quên mật khẩu" báo "chưa có ở backend"; "Điều khoản" và "Chính sách" là `href="#"`.
  - Đăng ký ghi "sẽ gửi email xác minh trước khi bạn tạo dự án đầu tiên" nhưng màn sau lại ghi xác minh chưa có và cho vào luôn.
  - Chân trang còn placeholder "Khóa luận · [Tên trường] · [Năm]".
  - Thứ tự Tab: Email → liên kết "Quên mật khẩu?" → Mật khẩu.
  - Điểm tốt: sai mật khẩu trả về "Email hoặc mật khẩu không chính xác." rõ ràng. [KC-thật]
- Hướng giải quyết: ẩn các tính năng chưa có thay vì để nút giả; thêm kiểm tra email; sửa câu chữ cho khớp hành vi; đưa liên kết "Quên mật khẩu?" xuống sau ô mật khẩu trong DOM; điền thông tin thật vào chân trang.
- File: `LoginPage.jsx:29`, `:55`, `:67`, `:72`, `:81`; `webapp/src/pages/auth/RegisterPage.jsx:46`, `:74`, `:145`, `:151`; `webapp/src/pages/auth/AuthLayout.jsx:31`, `:45`.

**F-25 · Accessibility cơ bản** · accessibility · [KC-mock trừ khi ghi khác]
- Mô tả:
  - Hộp thoại xác nhận và bảng sửa dữ liệu không giữ tiêu điểm bên trong (Tab 3 lần là ra menu phía sau) và không trả tiêu điểm về nút đã mở.
  - Menu tài khoản không đóng khi bấm ra ngoài hoặc nhấn Esc.
  - Nút chuông "Thông báo" không làm gì.
  - Phần giải thích dạng "?" chỉ dùng thuộc tính `title`, không dùng được bằng bàn phím hay màn hình cảm ứng.
  - Khối "Gộp nhóm kênh" bị khóa bằng `pointer-events-none` nên bàn phím vẫn vào và thao tác được. [Code]
  - Các tab (Bước 4, Bước 5) là nút thường, không có `role="tablist"` và phím mũi tên. [Code]
  - Nút phân trang "←" "→" không có nhãn; nhiều nút trùng tên ("Đặt về 0", "Sửa", "Chỉnh prior") không gắn ngữ cảnh. [Code]
  - Chọn kênh để xem minh hoạ dạng hàm chỉ bằng click vào dòng. [Code]
  - Tiêu đề tab trình duyệt luôn là "MMM Bayes".
  - Điểm tốt: có viền focus rõ, nhãn `sr-only` cho ô trong bảng, `role="alert"` / `role="status"`, mô tả `aria-label` cho biểu đồ, `lang="vi"`.
- Hướng giải quyết: dùng `<dialog>` gốc hoặc một hook bẫy tiêu điểm chung; menu tài khoản thành popover có xử lý click ngoài và Esc; thay `title` bằng tooltip có `aria-describedby`; dùng `inert` hoặc `disabled` thật cho khối bị khóa; đặt `document.title` theo trang; ẩn nút chuông cho tới khi có tính năng.
- File: `webapp/src/components/ui/ConfirmDialog.jsx:10-21`; `DataEditor.jsx:52-60`, `:250-251`; `webapp/src/components/layout/Topbar.jsx:53-72`; `ConfirmTab.jsx:15`; `webapp/src/pages/model/DiagTab.jsx:15`; `ResultsTab.jsx:14`, `:157`; `webapp/src/pages/upload/ChannelGroups.jsx:162`; `ModelPage.jsx:101-113`; `TransformsSection.jsx:205`; `webapp/index.html:11`.

**F-26 · Cài đặt — Lưu từng phần, thiếu kiểm tra** · lỗi chức năng · [Code]
- Mô tả: "Lưu cài đặt" gọi 3 request nối tiếp; request thứ hai lỗi thì ngưỡng chẩn đoán đã đổi còn tài khoản thì chưa, trong khi form vẫn báo lỗi chung. Không kiểm tra số phía trình duyệt. Đổi email không cần xác thực lại, không có đổi mật khẩu. Người dùng có thể nới ngưỡng R-hat/ESS để mọi lần fit đều "đạt".
- Hướng giải quyết: lưu theo từng khối với nút riêng, hoặc một endpoint gộp; giới hạn khoảng hợp lệ cho ngưỡng và gắn nhãn "ngưỡng đã bị nới" lên báo cáo; thêm đổi mật khẩu.
- File: `SettingsPage.jsx:65-93`, `:144-157`.

### Thấp

**F-27 · Thuật ngữ và ngôn ngữ chưa thống nhất** · UI-UX · [KC-mock]
- Tên sản phẩm: "MMM Lab" (tài liệu, `package.json`) và "MMM Bayes" (giao diện).
- Sidebar và nhãn trạng thái song ngữ ("Nháp · Draft", "Tổng quan / Overview"); phần còn lại thuần Việt.
- Từ tiếng Anh giữa giao diện tiếng Việt: ngành (Apparel, Beauty & Fitness…), Geometric, Weibull, Hill, Logistic, prior, fit, sampler, divergence, HDI, R-hat, ESS, pooling. Người làm marketing cần chú giải ngắn.
- Câu chữ theo ngữ cảnh khóa luận hoặc máy cá nhân: "dùng làm bằng chứng cho báo cáo khóa luận", "trên máy này", "Thư mục lưu dữ liệu", "Xóa toàn bộ dữ liệu cục bộ", trong khi app có đăng ký tài khoản và đăng nhập Google.
- Số thứ tự gây nhầm: thanh neo trong Bước 3 đánh "1 · 2 · 3" trùng cách gọi "bước 2", "bước 6"; lúc viết "Bước 1", lúc "bước 1".
- Ví dụ "Mỹ phẩm thuần chay" hiện cả khi ngành là Apparel; "Khuyến nghị ≥ 635 ngày" là con số khó hiểu.
- Hướng giải quyết: chốt một bảng thuật ngữ (kèm bản dịch và chú giải) rồi rà soát câu chữ; chọn một ngôn ngữ hiển thị.
- File: `AuthLayout.jsx:21`; `Nav.jsx:13-20`, `:135`; `webapp/src/components/layout/routes.js:20-26`; `webapp/src/pages/features/FeaturesPage.jsx:43`; `CompanyProfile.jsx:129`.

**F-28 · Điều hướng giữa các bước cuối chưa trọn** · luồng nghiệp vụ · [KC-mock]
- Bước 5 không có nút "Tiếp tục: Tối ưu ngân sách"; Bước 6 không có nút quay lại báo cáo.
- Trang khóa ở Bước 5/6 của dự án chưa có dữ liệu ghi "Về Bước 4", tới Bước 4 lại được bảo "Về Bước 1".
- Liên kết tên dự án mở "bước đang làm dở" (với dự án đã có báo cáo vẫn mở Bước 4).
- Trạng thái dự án chưa rõ nghĩa: "Hoàn tất" đi cùng "4 / 6 · Huấn luyện mô hình".
- Hướng giải quyết: thêm chân trang điều hướng cho Bước 5, 6; trang khóa trỏ thẳng tới bước chưa xong sớm nhất; định nghĩa lại trạng thái dự án theo bước.
- File: `ReportPage.jsx:77`, `:102`; `OptimizePage.jsx:487`; `ModelPage.jsx:156-160`; `routes.js:29-32`.

**F-29 · Bước 2, 3 — Chi tiết nhỏ** · UI-UX · [KC-mock]
- Bảng lỗi cấu trúc đổi độ rộng cột sau mỗi lần xử lý, nút nhảy vị trí; không có xử lý hàng loạt ("Đặt mọi chi tiêu âm về 0").
- Khi còn 0 lỗi, tiêu đề vẫn ghi "(0 dòng)" kèm dòng đỏ "✕ Chặn fit cho đến khi sửa xong".
- Ghi chú "chưa ánh xạ cột giảm giá…" là câu cố định, hiện cả khi đã ánh xạ. [Code]
- Ô `k` của ngoại lai nhận mọi chuỗi và gọi API theo từng phím gõ. [Code]
- "Lag tối đa" nhận 999 trên giao diện (giới hạn 60 chỉ là thuộc tính HTML); hình minh hoạ ghi "ngày 999" nhưng chỉ vẽ 14 cột.
- Ô chọn "Geometric" bị cắt chữ ở 1440px.
- File: `QualitySections.jsx:62-63`, `:69`, `:144-146`, `:284`; `TransformsSection.jsx:103`, `:122`, `:213`, `:220`.

**F-30 · Trang Dự án / Tệp — Thiếu thao tác quản lý** · luồng nghiệp vụ · [KC-mock]
- Không sửa được tên, mô tả dự án; không phân trang; ô tìm gọi API theo từng phím.
- Nút "Tải xuống" tệp gốc chỉ hiện ghi chú "chưa có ở backend".
- Đổi "Tệp nguồn" của dự án đã có ánh xạ sẽ gắn tệp mới ngay, không hỏi. [Code]
- File: `webapp/src/pages/ProjectsPage.jsx:64`, `:95`; `FilesPage.jsx:154`; `SourceCard.jsx:16-28`, `:49`.

**F-31 · Kỹ thuật và tài liệu** · UI-UX · [Code]
- Trang thật import hằng số từ thư mục mock (`ROLE_LABELS`, `PERIODS`), và mọi module mock được tải cả ở chế độ thật [KC-thật qua danh sách request].
- Tài liệu quy ước giao diện mô tả bảng màu `#356859` và font Inter/IBM Plex, còn code dùng `#0e5e5a` và Be Vietnam Pro theo token mới; cấu trúc thư mục trong file cũng đã cũ.
- `index.html` tải font Material Symbols nhưng không nơi nào dùng.
- `docs/pipeline.md`, `architecture.md`, `user-guide.md` và `scripts/seed_data.py` rỗng: không có tài khoản thử, không có mô tả luồng để đối chiếu.
- File: `MappingTable.jsx:1`; `ReportPage.jsx:6`; `webapp/tailwind.config.js:8-27`; `webapp/index.html:10`.

## 3. Điểm làm tốt nên giữ

- Trạng thái đang tải / rỗng / lỗi nhất quán qua `AsyncView`, có nút "Thử lại".
- Trang khóa ở các bước sau có lời giải thích và nút quay lại.
- Mọi con số kết quả đi kèm khoảng HDI; nhãn "Không đủ bằng chứng" được giải thích là kết quả hợp lệ.
- Bước 2 có xem trước trước khi áp dụng, lịch sử thao tác và hoàn tác; cảnh báo "Đừng gán sự kiện chỉ vì doanh thu cao" ở Bước 3 là hướng dẫn nghiệp vụ tốt.
- Bước 6 kiểm tra tính khả thi của ràng buộc ngay khi nhập và có nút "Cân lại theo ngân sách".
- Bố cục không tràn ngang ở 375px; bảng rộng có vùng cuộn riêng.

## 4. Thứ tự ưu tiên nên sửa (đã cập nhật sau đợt backend thật)

1. **F-01, F-03** — số tiền và kịch bản ở Bước 6 sai. Đã tái hiện trên backend thật, và một kịch bản có sẵn trong tài khoản đã mang dấu hiệu của lỗi này (xem B-08).
2. **F-02** — tải tệp ở trang Tệp hỏng hẳn trên backend thật (400), sửa một dòng.
3. **B-01** — bản sửa dữ liệu `_vN.parquet` lộ ra danh sách Tệp và ô chọn tệp nguồn, kèm nút xóa. Rủi ro mất dữ liệu.
4. **B-05, F-12, B-04** — báo cáo hiện "Doanh thu do quảng cáo 107%", ROI ≈ 10 bị cắt khỏi trục, đơn vị "/ ngày" cho dữ liệu tuần. Cần chốt nghiệp vụ (ROI hay ROAS, kiểm tra hợp lý) rồi sửa hiển thị.
5. **F-04, F-09** — câu "bản giả lập" và bộ lọc 2024/2025 đang hiện trên kết quả thật của dữ liệu 2022–2025.
6. **B-02, B-03** — thẻ lỗi fit không hiểu nhóm lỗi `model` và lộ lỗi SQL thô; engine giả đang hỏng nên không thử được hàng đợi.
7. **F-05, F-07, F-30 (đổi tệp nguồn)** — các đường mất dữ liệu im lặng.
8. **F-06, F-08, F-10** — trạng thái bước thật, quy tắc chặn giá trị thiếu, xử lý hết phiên.
9. **F-11, B-08, F-15, F-16** — hoàn thiện trang Tối ưu: kịch bản mở lại và xóa được, bảng không vỡ, nút tính dễ thấy.
10. **F-13, F-14, B-06, B-07** rồi phần còn lại (định dạng số/ngày, validate form, accessibility, thuật ngữ).

## 5. Kiểm thử với backend thật và API (đợt 2)

### 5.1 Phạm vi và dữ liệu thử đã tạo

Đăng nhập bằng tài khoản người dùng cấp, chỉ trên `localhost:5173`. Không xóa hay ghi đè dữ liệu có sẵn, không đổi cài đặt hay mật khẩu. Sau khi xong đã dừng backend, frontend và worker giả; tiến trình LOCO không bị đụng tới.

Dữ liệu thử còn lại trong tài khoản, để bạn tự dọn:

| Thứ đã tạo | Ở đâu | Cách dọn |
|---|---|---|
| Dự án **"TEST-UX kiểm thử (xóa được)"** (id 22), kèm hồ sơ "TEST-UX Co", 2 bản sửa dữ liệu, 1 lần fit giả bị lỗi | Trang Dự án | Xóa dự án ở trang Dự án (xóa luôn fit và các bản `_v2`, `_v3`) |
| Tệp **`TEST-UX-daily.csv`** (id 47, 418 dòng tự sinh) | Trang Tệp dữ liệu | Xóa ở trang Tệp sau khi đã xóa dự án |
| Kịch bản **"TEST-UX vượt ngân sách (xóa được)"** (id 5) | Dự án "Demo luong", Bước 6 | Không có chức năng xóa trên giao diện hay API; phải xóa trong bảng `budget_scenarios` |
| Khoảng 15 dòng nhật ký hoạt động | Trang Hoạt động | Không cần dọn |

Không tạo ngành phụ mới, không tạo tệp rác (lần thử tải ở trang Tệp bị backend từ chối).

### 5.2 Kiểm lại F-01 → F-31

Không phát hiện nào hóa ra chỉ do mock. Một mục giảm nhẹ, một mục tăng.

| Mục | Kết quả trên backend thật |
|---|---|
| F-01 | **Còn đúng.** Gõ `2144116.5` → "ngân sách (21.441.165)" |
| F-02 | **Còn đúng, nay đã kiểm chứng.** `POST /api/files` không có `?name=` → 400; giao diện báo "Chỉ nhận tệp .csv." cho một tệp `.csv` hợp lệ. Tải từ Bước 1 thì chạy đúng (201) |
| F-03 | **Còn đúng.** Kịch bản thử lưu với tổng chỉnh tay 2.528.194, ngân sách 2.144.116, doanh thu dự kiến là của phương án đề xuất. Backend lưu nguyên body, không kiểm tra |
| F-04 | **Còn đúng.** Cả hai câu "bản giả lập" hiện trên kết quả thật |
| F-05 | **Còn đúng.** Đổi Google sang Weibull không lưu → `model-config` vẫn `Geometric · 28` |
| F-06 | **Còn đúng.** Dự án "Demo luong" có `current_step = modeling` nhưng mở Bước 6 thì bước 1–5 đều tick |
| F-07 | **Giảm xuống Trung bình.** Backend từ chối `abc` (400 "Giá trị “abc” không phải số."), nên dữ liệu không hỏng; giao diện vẫn nhận và đếm là thay đổi. Phần đóng hộp thoại mất thay đổi không kiểm lại (code không phụ thuộc backend) |
| F-08 | **Còn đúng.** `quality/complete` trả 200 khi còn 10 ô thiếu và 3 ngày thiếu. Đây là thiết kế theo `api-spec.md`; fit sẽ dừng với lỗi dữ liệu nếu doanh thu còn thiếu, tức là người dùng chỉ biết sau khi đã chờ fit |
| F-09 | **Còn đúng.** Dữ liệu "Demo luong" trải 2022–2025 nhưng chỉ chọn được 2024, 2025 |
| F-10 | **Còn đúng, nay kiểm chứng đủ.** Sau khi phiên bị hủy, bấm sang trang Dự án vẫn ở trong app; từng khối hiện "Không tải được dữ liệu · Chưa đăng nhập. · Thử lại · Sao chép lỗi" |
| F-11 | **Còn đúng.** Kịch bản có sẵn chỉ hiện sau khi bấm tính |
| F-12 | **Còn đúng**, xem thêm B-05 |
| F-14 | **Còn đúng.** Trục ROI 0–4 trong khi ROI thật là 3,6–11,9: mọi kênh bị cắt ở mép phải |
| F-17 | **Còn đúng.** Ô ngân sách hiện `2144116` |
| F-18 | **Còn đúng.** `PUT mapping` trả 400 một lỗi; bộ đếm vẫn "3 / 3" |
| F-19 | **Còn đúng.** API trả trạng thái dự án `error`, thanh trên vẫn "Nháp · Draft" |
| F-22 | **Còn đúng.** "Xóa, giữ dòng đầu" ghi ngay, không hỏi |
| F-29 | **Còn đúng một phần.** `k=abc` → 422 với câu chung "Dữ liệu gửi lên không hợp lệ"; lag 999 được backend chặn với câu rõ ràng "Lag tối đa phải từ 1 đến 60 ngày." |
| F-30 | **Mục "đổi tệp nguồn không hỏi" tăng lên Cao.** `api-spec.md` xác nhận đổi tệp sẽ bỏ ánh xạ, nhóm kênh và mọi bản sửa. Không chạy thử vì là thao tác phá hủy |
| F-31 | **Còn đúng.** Module mock vẫn được tải ở chế độ thật |
| F-13, F-15, F-16, F-20, F-21, F-23 → F-28 | Không phụ thuộc backend hoặc không quan sát lại được vì khung Browser bị ẩn; giữ nguyên |

Phân quyền: truy cập dự án, lần fit, job không thuộc tài khoản đều trả 404 với thông báo tiếng Việt. Đạt.

### 5.3 Phát hiện mới (B-01 → B-11)

**B-01 · Bản sửa dữ liệu lộ ra như tệp người dùng** · lỗi chức năng · **Cao** · [KC-thật]
- Mô tả: mỗi thao tác sửa ở Bước 2 tạo một tệp `<tên>_vN.parquet`, và các tệp này xuất hiện trong `GET /api/files`. Hệ quả: trang Tệp liệt kê chúng là "Chưa dùng trong dự án nào" kèm nút xóa; ô "Tệp nguồn" ở Bước 1 của dự án khác cho chọn chúng dưới nhãn "Chọn tệp CSV". `api-spec.md` ghi danh sách này "chỉ gồm tệp gốc".
- Tái hiện: làm 2 thao tác sửa ở Bước 2 → trang Tệp có thêm `TEST-UX-daily_v2.parquet`, `_v3.parquet`.
- Hướng giải quyết: backend lọc theo `parent_dataset_id IS NULL`; frontend không nên dựa vào `project_id == null` để coi là tệp tự do.
- File: `src/api/files.py:14-16` (và service tương ứng); `webapp/src/pages/upload/SourceCard.jsx:14`.

**B-02 · Bước 4 — Thẻ lỗi fit không khớp với API** · lỗi chức năng · **Cao** · [KC-thật]
- Mô tả: API trả `category: "model"` (đặc tả: `data | model`), frontend chỉ biết `data / features / sampler / unknown`. Kết quả: dòng "Nhóm lỗi:" để trống và không có nút hướng dẫn nào. Phần "nguyên nhân" hiện nguyên câu lỗi SQL (`null value in column "model_id"…`), phần "nguyên văn" hiện traceback có đường dẫn thư mục trên máy chủ.
- Hướng giải quyết: thống nhất danh mục nhóm lỗi giữa hai bên và có nhánh mặc định; backend trả câu thông báo cho người dùng, giữ chi tiết kỹ thuật ở log; ẩn đường dẫn nội bộ.
- File: `webapp/src/pages/model/FitTab.jsx:116-117`, `:129-141`, `:146`; `docs/system/api-spec.md:127`.

**B-03 · Engine giả (`MMM_ENGINE=fake`) đang hỏng** · lỗi chức năng (backend) · **Cao** · [KC-thật]
- Mô tả: fit giả chạy qua 4 giai đoạn trong 2 giây rồi lỗi ở "Chẩn đoán" vì ghi `model_artifacts` với `model_id` rỗng. Tài liệu giới thiệu đây là cách thử hàng đợi, nhưng hiện không thể đi tới trạng thái thành công.
- Ngoài phạm vi webapp; cần phiên backend xử lý. Log đầy đủ nằm trong log của worker.

**B-04 · Báo cáo giả định dữ liệu theo ngày** · UI-UX · **Cao** · [KC-thật]
- Mô tả: dự án "Demo luong" có dữ liệu theo tuần (209 dòng, 2022–2025). Nhãn vẫn ghi "USD / ngày", "giá trị từng ngày", "chi tiêu / ngày". Biểu đồ "Doanh thu thật và dự đoán" chỉ có hai nhãn trục thời gian (01/2024, 07/2024) cho bốn năm, vì chỉ đánh dấu những điểm rơi đúng ngày 01/01 hoặc 01/07. Biểu đồ phân rã ngay bên dưới thì có đủ nhãn.
- Hướng giải quyết: backend trả tần suất dữ liệu trong `GET /api/fits/{id}`; nhãn đơn vị theo tần suất; chọn mốc trục theo điểm đầu tiên của mỗi nửa năm thay vì so khớp ngày.
- File: `webapp/src/pages/report/charts.jsx:28`; `webapp/src/pages/report/ResultsTab.jsx:53`, `:67`, `:233`; `webapp/src/pages/features/SpikesSection.jsx:36`.

**B-05 · Báo cáo hiện số vô lý mà không cảnh báo** · luồng nghiệp vụ · **Cao** · [KC-thật]
- Mô tả: với lần fit thật, thẻ "Doanh thu do quảng cáo" ghi **107%** (HDI 95–118%), ROI các kênh từ 3,6 đến 11,9, mọi kênh "✓ Có lãi" và "Chi thêm vẫn có lãi". Chỉ có nhãn chung "chưa đáng tin" do chẩn đoán hội tụ; không có kiểm tra nào chỉ ra tổng đóng góp vượt 100% doanh thu. `api-spec.md` đã ghi nhận phần kiểm tra này chưa có.
- Hướng giải quyết: thêm kiểm tra hợp lý (đóng góp quảng cáo > 100%, nền âm) và hiện cảnh báo riêng trên thẻ; khi vi phạm thì không hiện kết luận "Có lãi".
- File: `ResultsTab.jsx:30-33`, `:167`; `docs/system/api-spec.md:174`.

**B-06 · Hồ sơ doanh nghiệp hứa prior phân cấp chưa tồn tại** · luồng nghiệp vụ · **Trung bình** · [KC-thật]
- Mô tả: chọn ngành phụ thì hiện "✓ Có trong mô hình phân cấp — prior… học từ 1 doanh nghiệp", trong khi cùng dòng ghi "phiên bản mô hình: chưa có mô hình nền" và prior thực tế là hằng số 2,0 (1,2–3,1). Danh mục thật chỉ có một ngành "ecommerce"; ngành phụ là chữ người dùng tự gõ, dùng chung (đang có "Apparrel" sai chính tả), và không có cách thêm ngành.
- Hướng giải quyết: khi chưa có mô hình nền, đổi câu thành "dùng prior chung"; cho thêm ngành hoặc ẩn trường; kiểm soát việc thêm ngành phụ vào danh mục chung.
- File: `webapp/src/components/layout/CompanyProfile.jsx:101-108`, `:148-159`.

**B-07 · Nhật ký không ghi kết quả fit** · lỗi chức năng (backend) · **Trung bình** · [KC-thật]
- Mô tả: có dòng "Bắt đầu lần fit #1" với `result: running`, nhưng không có dòng nào khi fit thất bại hay hoàn tất; dòng cũ giữ `running` mãi (cả với lần fit thật ngày 05/11).
- Hướng giải quyết: worker ghi một dòng khi job kết thúc và cập nhật `result`.

**B-08 · Kịch bản không sửa, không xóa được ở bất kỳ đâu** · luồng nghiệp vụ · **Trung bình** · [KC-thật]
- Mô tả: API chỉ có GET và POST cho kịch bản. Kịch bản sai tồn tại vĩnh viễn. Trong tài khoản đã có kịch bản "đề xuất" với tổng chỉnh tay 1.100 trên ngân sách 2.144.116 và doanh thu dự kiến của phương án đề xuất, tức là F-01/F-03 đã xảy ra khi dùng thật.
- Hướng giải quyết: thêm DELETE và đổi tên; kiểm tra tổng phân bổ ở backend khi lưu.
- File: `docs/system/api-spec.md:159`; `OptimizePage.jsx:371-409`.

**B-09 · Dự án không tồn tại không có trang báo lỗi riêng** · UI-UX · **Thấp** · [KC-thật]
- Mô tả: mở `/projects/999/quality` thì vẫn hiện khung 6 bước, breadcrumb `#999` và khối "Không tải được tập dữ liệu · Thử lại · Sao chép lỗi".
- Hướng giải quyết: khi `GET /api/projects/{id}` trả 404, hiện trang "Không tìm thấy dự án" có nút về danh sách.
- File: `webapp/src/pages/quality/QualityPage.jsx:90-118` (và các trang bước khác); `Nav.jsx:72-73`.

**B-10 · Vài chỗ lệch nhỏ giữa API và giao diện** · UI-UX · **Thấp** · [KC-thật trừ khi ghi khác]
- Thẻ "Dự án" ở Tổng quan chỉ liệt kê hoàn tất / đang xử lý / nháp; tài khoản thật có 1 dự án cảnh báo và 1 dự án lỗi không được nhắc tới. [Code + dữ liệu thật]
- Đổi "Giai đoạn" không làm đổi ROI và đường phản hồi (đúng theo đặc tả), nhưng giao diện không ghi chú, dễ tưởng bộ lọc hỏng.
- Frontend gửi thừa tham số `period=`; `GET /api/activity?days=abc` trả 200 với toàn bộ nhật ký thay vì 422.
- Tab "So sánh trong ngành" hiện đầy đủ bộ chọn rồi báo "Chưa có dữ liệu so sánh trong ngành"; nên ẩn tab cho tới khi có dữ liệu.
- File: `webapp/src/pages/OverviewPage.jsx:34-38`; `webapp/src/api/report.js:15`.

**B-11 · Quy tắc mật khẩu lệch giữa giao diện và đặc tả** · lỗi chức năng · **Trung bình** · [Chỉ đối chiếu đặc tả, chưa chạy]
- Mô tả: form đăng ký coi mật khẩu 8 ký tự là đạt; `api-spec.md` ghi backend yêu cầu từ 12 ký tự. Người dùng đạt cả ba dấu ✓ vẫn có thể bị từ chối. Cũng theo đặc tả, cài đặt hệ thống (số fit song song, thông báo) dùng chung toàn hệ thống nhưng tài khoản nào cũng sửa được.
- File: `webapp/src/pages/auth/RegisterPage.jsx:16`; `docs/system/api-spec.md:18`, `:166`.

### 5.4 Phần chưa kiểm được và lý do

| Phần | Lý do |
|---|---|
| Fit thành công từ đầu tới cuối, tab Chẩn đoán của lần fit mới, chuyển tab tự động, thông báo trình duyệt | Engine giả lỗi (B-03); không chạy fit thật để không tranh CPU với tiến trình LOCO |
| "Dừng fit", trạng thái xếp hàng, nhiều job, mất kết nối SSE | Fit giả kết thúc sau 2 giây; kết nối SSE có mở và trả 200 |
| Báo cáo và Tối ưu cho dự án thử | Dự án thử không có lần fit thành công; hai bước này kiểm trên dự án "Demo luong" (chỉ đọc, cộng một kịch bản thử) |
| Đăng ký tài khoản, đổi cài đặt, xóa dự án/tệp, "Xóa toàn bộ dữ liệu", đổi tệp nguồn | Thao tác tạo tài khoản hoặc phá hủy trên tài khoản thật; không được phép |
| Nhóm kênh, thêm sự kiện lịch, sự kiện tương lai, tải bản đã xử lý, "Vẫn xem" kết quả chưa đạt | Chưa chạy trong đợt này để hạn chế dữ liệu thử; ở mock hoạt động bình thường |
| Kiểm tra bằng mắt (bố cục, biểu đồ) trên dữ liệu thật | Khung Browser bị ẩn nên không chụp được màn hình; chỉ đọc DOM và request |
| Hết phiên tự nhiên sau 8 giờ | Giả lập bằng cách gọi đăng xuất từ một request khác |

## 6. Đợt sửa lỗi theo thứ tự ưu tiên ở mục 4 (14/11/2026)

Phạm vi: sửa theo danh sách ở mục 4, từ trên xuống. Chưa commit (thay đổi nằm cạnh các thay đổi dở dang khác trong cây làm việc). `npm run build` đạt; `pytest src/tests/api/test_fit_runner.py src/tests/api/test_budget_allocation.py` đạt 24/24 (gồm 3 test mới). Kiểm tra giao diện trên trình duyệt **chưa làm được** vì khung Browser bị ẩn; phần logic thuần (đọc số tiền, tiến độ bước) đã kiểm bằng Node.

Ký hiệu: ✅ đã sửa · ◐ sửa một phần · ⬜ chưa làm.

### 6.1 Đã sửa

| Mục | Trạng thái | Đã làm | File chính |
|---|---|---|---|
| F-01 | ✅ | Hàm `parseAmount` mới: `52127.5`, `52.127,5`, `52127,5` đều ra đúng; chuỗi mơ hồ (`1.2.3`, `abc`) trả NaN và ô báo lỗi tại chỗ. Ô tiền dùng `AmountInput` (định dạng lại `52.127` khi rời ô). Lưu ý: `1.100` được hiểu là 1.100 (dấu chấm nghìn), đúng với định dạng Việt Nam | `lib/format.js`, `components/ui/AmountInput.jsx`, `OptimizePage.jsx` |
| F-03, B-08 (một phần) | ✅ | Nút Lưu kịch bản bị khóa khi tổng chỉnh tay lệch ngân sách hoặc chưa "Tính lại"; các thẻ kết quả mờ đi khi số chỉnh tay chưa tính lại; backend trả 400 nếu tổng phân bổ lệch ngân sách quá 1 đơn vị. Có thêm `DELETE /api/projects/{id}/scenarios/{sid}` và nút Xóa (có hỏi xác nhận). Chưa có đổi tên | `OptimizePage.jsx`, `src/services/optimize_service.py`, `src/api/optimize.py`, `docs/system/api-spec.md` |
| F-02 | ✅ | Trang Tệp gửi nội dung tệp kèm `?name=`; kiểm tra đuôi `.csv` và 50 MB trước khi gửi | `FilesPage.jsx`, `api/files.js` |
| B-01 | ✅ | `GET /api/files` chỉ trả tệp gốc (`parent_dataset_id IS NULL`); `DELETE` một phiên bản sửa trả 409. Ô chọn tệp nguồn cũng lọc `_vN.parquet` phòng backend cũ | `src/services/files_service.py`, `SourceCard.jsx` |
| B-05 | ◐ | Khi "Doanh thu do quảng cáo" > 100% hiện cảnh báo đỏ ở thẻ, cột "Kết luận" và khối ROI biên đổi thành "Cần fit lại trước khi kết luận". Chưa thêm kiểm tra phía backend | `ResultsTab.jsx` |
| F-12 | ◐ | Bỏ chữ "Có lãi" / "lỗ biên"; kết luận ghi "thu về nhiều hơn chi" và có chú thích "ROI tính trên doanh thu, chưa trừ giá vốn; cần ROI > 1 ÷ biên lợi nhuận". Chưa thêm trường biên lợi nhuận | `ResultsTab.jsx` |
| B-04 | ✅ | Backend trả `date_from`, `date_to`, `step_days` trong `GET /api/fits/{id}`; nhãn đơn vị theo tuần / ngày; trục thời gian đánh nhãn điểm đầu mỗi nửa năm nên dữ liệu tuần có đủ nhãn | `src/services/report_service.py`, `charts.jsx`, `ResultsTab.jsx` |
| F-14 | ◐ | Trục ROI tự nới theo bội của 4, thanh vượt trục có dấu ›; đường phản hồi có vạch số (0, mức chi hiện tại, tối đa) và tiếp tuyến không còn bị cắt sai độ dốc; giải thích từng dòng ROI dùng `<details>` (dùng được bằng bàn phím). Chưa làm tooltip cho biểu đồ phân rã; chữ trục còn co theo SVG | `charts.jsx`, `ResultsTab.jsx` |
| F-04 | ✅ | Câu "bản giả lập" chỉ hiện khi `VITE_API_MOCKS=on`; nút Xuất báo cáo bọc lỗi và báo trung tính "chưa được hỗ trợ" kèm gợi ý In/PDF | `ResultsTab.jsx`, `OptimizePage.jsx`, `ReportPage.jsx` |
| F-09 | ✅ | Bộ lọc Giai đoạn sinh theo các năm trong `date_from`/`date_to`; bỏ import từ thư mục mock. Ghi chú rõ ROI và đường phản hồi không đổi theo giai đoạn | `ReportPage.jsx`, `api/report.js` |
| B-02 | ✅ | Giao diện nhận nhóm lỗi `model` (và nhóm lạ) với nhãn và hướng dẫn riêng. Backend trả câu thông báo thân thiện; chi tiết kỹ thuật vào `raw` đã bỏ đường dẫn máy chủ | `FitTab.jsx`, `src/services/fit_runner.py` |
| B-03 | ✅ (có test, chưa chạy worker thật) | Nguyên nhân: worker nhận job trước khi API kịp gắn `entity_id`, nên `model_id` rỗng. Worker nay đọc lại liên kết `models.run_id` (chờ tối đa 5 giây). Test mới `test_job_claimed_before_the_model_link_reads_the_model_id_again` | `src/services/fit_runner.py` |
| B-07 | ✅ | Worker ghi dòng "Hoàn tất / Lần fit #N bị lỗi / Đã dừng" vào nhật ký và đóng dòng `running` của lúc bắt đầu | `src/services/fit_runner.py` |
| F-05 | ✅ | Còn thay đổi adstock/bão hòa/prior chưa lưu thì nút "Tiếp tục" bị khóa kèm lý do, và trình duyệt cảnh báo khi đóng tab. Lag ngoài 1–60 bị chặn ngay trên giao diện. "Khôi phục mặc định" có hỏi xác nhận | `FeaturesPage.jsx`, `TransformsSection.jsx` |
| F-07 | ✅ | Ô nhập chữ có viền đỏ, không tính là thay đổi và chặn nút Lưu; đóng hộp thoại (✕, Hủy, Esc) khi còn thay đổi thì hỏi; đổi trang/bộ lọc thì bỏ chọn dòng; hộp thoại giữ tiêu điểm bàn phím | `DataEditor.jsx`, `hooks/useFocusTrap.js` |
| F-30 (đổi tệp nguồn) | ✅ | Đổi hoặc tải tệp mới cho dự án đã có tệp thì hỏi xác nhận, nêu rõ sẽ mất ánh xạ, nhóm kênh, bản sửa | `SourceCard.jsx` |
| F-08 | ✅ | Theo quyết định của chủ dự án: còn ô trống hoặc ngày thiếu thì không sang được Bước 3. Nút "Tiếp tục" bị khóa kèm số ô còn thiếu; backend `POST …/quality/complete` trả 409 với danh sách cột và số ô. Ngoại lai và cảnh báo vẫn không chặn. Test mới `test_incomplete_reason_blocks_on_any_gap` | `QualityPage.jsx`, `src/services/quality_frame.py`, `src/services/quality_service.py` |
| F-06 | ✅ | Backend trả `steps` trong dự án; sidebar tick ✓ theo tiến độ thật (và đọc được bằng trình đọc màn hình), không theo trang đang mở | `src/services/projects_service.py`, `Nav.jsx`, `routes.js` |
| F-10 | ✅ | 401 ở bất kỳ request nào đưa về đăng nhập kèm thông báo "Phiên đã hết hạn"; backend tắt hiện màn "Không kết nối được máy chủ" có nút Thử lại; đường dẫn quay lại giữ `?tab=…` | `api/client.js`, `AuthContext.jsx`, `LoginPage.jsx` |
| F-19 | ◐ | Sidebar tải lại ngay khi lưu hồ sơ, bắt đầu hoặc dừng fit; ô Worker nền hỏi lại mỗi 5 giây khi có fit (30 giây khi rảnh); đổi bước không còn nháy khung chờ nhờ bộ nhớ đệm dự án. Chưa có bộ nhớ đệm cho các khối khác | `hooks/useProject.js`, `lib/bus.js`, `Nav.jsx` |
| F-11 | ◐ | "Kịch bản đã lưu" luôn hiện khi vào trang, xem được phân bổ, xóa được, cảnh báo kịch bản có tổng lệch. Chưa có "Mở lại" và so sánh | `OptimizePage.jsx` |
| F-15, F-16 | ✅ | Ghi chú xuống dưới tên kênh, bảng bớt cột; nút tính dính đáy cột tham số, đổi nhãn "Tính lại" khi tham số đã đổi, cuộn và chuyển tiêu điểm tới kết quả; báo lỗi khoảng ngày tại chỗ | `OptimizePage.jsx` |
| B-09 | ✅ | Dự án không tồn tại (404) hiện trang "Không tìm thấy dự án" có nút về danh sách | `AppShell.jsx`, `hooks/useProject.js` |
| F-25 | ◐ | Hộp thoại xác nhận và bảng sửa giữ tiêu điểm; menu tài khoản đóng khi bấm ngoài hoặc Esc; bỏ nút chuông không hoạt động; `document.title` theo trang | `ConfirmDialog.jsx`, `Topbar.jsx`, `AppShell.jsx` |
| F-24, F-20 | ◐ | Đăng nhập: kiểm tra email, báo lỗi và đưa tiêu điểm tới đúng ô, bỏ nút Google giả, ô "Ghi nhớ" không có tác dụng và liên kết `href="#"`, đặt "Quên mật khẩu?" sau ô mật khẩu. Đăng ký chưa sửa | `LoginPage.jsx` |
| F-27 | ◐ | Thống nhất tên "MMM Lab"; bỏ nhãn tiếng Anh song song ở sidebar và trạng thái dự án | `Nav.jsx`, `routes.js`, `AuthLayout.jsx`, `index.html` |
| F-28 | ◐ | Bước 5 có nút "Tiếp tục: Tối ưu ngân sách" và quay lại Chẩn đoán; Bước 6 có nút quay lại Báo cáo | `ReportPage.jsx`, `OptimizePage.jsx` |
| F-13 | ◐ | Sidebar dính khi cuộn ở màn rộng. Chưa làm phần thu gọn menu ở mobile/tablet | `Nav.jsx` |
| F-29 | ◐ | Lag tối đa ngoài 1–60 bị chặn ở giao diện | `TransformsSection.jsx` |

### 6.1b Đợt sửa thứ hai (cùng ngày, sau quyết định về F-08)

| Mục | Trạng thái | Đã làm | File chính |
|---|---|---|---|
| F-18 | ✅ | Bộ đếm "x / 3 vai trò" và khối "Thành phần khả dụng" chỉ tính dòng hợp lệ; khóa "Lưu ánh xạ" và "Lưu & kiểm tra chất lượng" khi còn dòng sai, liệt kê từng dòng sai (bấm để nhảy tới ô) và có liên kết tới form hồ sơ doanh nghiệp | `MappingTable.jsx`, `UploadPage.jsx`, `CompanyProfile.jsx` |
| F-21 | ✅ | Ô tên sự kiện ghi "bắt buộc" và hiện "Nhập tên để lưu" / "✓ Đã lưu"; các nhóm radio đổi chế độ có `name` riêng theo từng mốc, không còn ảnh hưởng lẫn nhau | `SpikesSection.jsx` |
| F-22 | ✅ | "Dừng fit" có hộp xác nhận nêu tiến độ sẽ mất; "Xóa, giữ dòng đầu" và "Xóa dòng" ngoại lai hỏi trước; mọi thao tác xử lý dữ liệu báo kết quả và chỉ tới "Lịch sử xử lý" để hoàn tác; nút khuyến nghị ("Cộng gộp") là nút chính, nút xóa chỉ viền | `FitTab.jsx`, `QualitySections.jsx` |
| F-23 | ◐ | Gộp "Chỉnh cấu hình" và "Fit lại" thành một nút ở thẻ Đã dừng / Lỗi; liên kết sửa ở Bước 3 có neo mục; đổi nhãn sampler thành "Xem thông số sampler (đọc)". Chưa làm: xin quyền thông báo trình duyệt khi vào tab, gộp hai lần bấm xác nhận + bắt đầu fit | `FitTab.jsx`, `ConfirmTab.jsx` |
| F-17 | ◐ | `format.js` là nơi duy nhất định dạng số, đọc tùy chọn "Định dạng số" ở Cài đặt (vi/en) ngay khi đăng nhập và sau khi lưu; ngày giờ có năm. Chưa thay ô ngày của trình duyệt (`mm/dd/yyyy`) | `lib/format.js`, `report/ui.jsx`, `AuthContext.jsx`, `SettingsPage.jsx` |
| F-26 | ✅ | Kiểm tra từng ô trước khi lưu (R-hat 1–1,5, ESS ≥ 1, divergence ≥ 0, HDI 50–100); lưu riêng từng nhóm và báo rõ nhóm nào đã lưu nếu lỗi giữa chừng; cảnh báo khi ngưỡng bị nới so với mặc định. Chưa có đổi mật khẩu, chưa xác thực lại khi đổi email | `SettingsPage.jsx` |
| B-11 | ✅ | Form đăng ký đòi 12 ký tự, khớp backend (`src/api/app.py`); nhóm "Hệ thống" ghi rõ là dùng chung toàn hệ thống. Chưa giới hạn quyền sửa cài đặt hệ thống (cần quyết định) | `RegisterPage.jsx`, `SettingsPage.jsx` |
| F-24 | ◐ | Đăng ký: kiểm tra email, bỏ nút Google giả, bỏ ô đồng ý điều khoản trỏ `href="#"`, màn sau đăng ký nói đúng "chưa gửi email xác minh". Chưa sửa trang Quên mật khẩu và chân trang "[Tên trường]" | `RegisterPage.jsx` |
| B-06 | ✅ | Khi chưa có mô hình nền hiện "Chưa có mô hình nền, dùng prior chung" thay vì "Có prior học được"; ví dụ ngành phụ trung tính. Chưa có cách thêm ngành mới vào danh mục | `CompanyProfile.jsx` |
| B-10 | ◐ | Thẻ "Dự án" ở Tổng quan thêm số dự án cảnh báo và lỗi; tab "So sánh trong ngành" không hiện bộ chọn khi chưa có dữ liệu; `GET /api/activity?days=abc` trả 422; bỏ tham số `period=` thừa. Chưa thêm ghi chú "đổi Giai đoạn không đổi ROI" ở mọi nơi (đã có ở khối ROI) | `OverviewPage.jsx`, `CompareTab.jsx`, `src/api/activity.py` |
| F-31 | ◐ | Trang thật không import hằng số từ thư mục mock; bỏ font Material Symbols không dùng; cập nhật tài liệu quy ước giao diện (màu, font, cấu trúc) cho khớp code. Các tài liệu `docs/pipeline.md`, `architecture.md`, `user-guide.md` vẫn rỗng | `MappingTable.jsx`, `CalendarSection.jsx`, `index.html` |
| F-25 | ◐ | Hai thanh tab (Bước 4, Bước 5) dùng `TabBar` có `role="tablist"`, phím ←/→/Home/End. Còn lại: "?" dùng `title`, khối nhóm kênh khóa bằng `pointer-events-none`, nút trùng tên | `components/ui/TabBar.jsx` |
| F-13 | ◐ | Dưới 1024px sidebar thu thành nút "Menu" thay vì chiếm hơn một màn hình. Chưa làm stepper ngang và panel hồ sơ dạng thu gọn | `AppShell.jsx` |
| F-14 | ◐ | Biểu đồ phân rã có tooltip theo tuần liệt kê từng thành phần. Chữ trục vẫn co theo độ rộng SVG | `charts.jsx` |

### 6.1c Thêm ngành mới (theo chỉ đạo sau 6.1b)

| Mục | Trạng thái | Đã làm | File chính |
|---|---|---|---|
| B-06 (phần thêm ngành) | ✅ | Kiểm tra DB: bảng `verticals` và `subverticals` chỉ có tên (cùng `created_by`, `created_at`), không có thông tin nào khác, nên cho thêm mới ngay trong Hồ sơ doanh nghiệp. Ô Ngành có thêm lựa chọn "Khác — thêm ngành mới" kèm ô "Tên ngành mới" (tối đa 100 ký tự); ngành mới chưa có ngành phụ nên phải nhập kèm tên ngành phụ mới. Backend (`industry_id = "__new__"` + `new_industry_name`) lưu vào bảng `verticals` bằng `get_or_create_vertical` (trùng tên không phân biệt hoa thường thì dùng lại ngành cũ), danh mục tải lại sau khi lưu. Ngành chưa có prior học riêng dùng nhóm "(khác)" của bảng prior, nên fit vẫn chạy. Test mới cho 3 trường hợp sai; 208 test API đạt | `src/services/projects_service.py`, `CompanyProfile.jsx`, `api/projects.js`, `docs/system/api-spec.md`, `src/tests/api/test_workspace_services.py` |

Lưu ý: danh mục ngành dùng chung giữa mọi tài khoản và mọi người dùng thêm được, nên có thể xuất hiện ngành gõ sai chính tả. Cách xử lý đã đề xuất ở 7.3 (admin đổi tên, gộp).

### 6.2 Chưa làm

- **Đã chuyển thành đề xuất ở mục 7 (chưa làm vội):** biên lợi nhuận gộp (F-12), kiểm tra độ hợp lý ở backend (B-05), vai trò admin cho cài đặt hệ thống (B-11).
- **Việc UI còn lại:** "Mở lại" và so sánh kịch bản, đổi tên kịch bản (F-11, B-08); sửa tên/mô tả dự án, phân trang, tải xuống tệp gốc (F-30); trang Quên mật khẩu và chân trang đăng nhập còn placeholder (F-24); biểu mẫu tạo dự án và hồ sơ doanh nghiệp vẫn báo lỗi dạng khối hệ thống (F-20); xin quyền thông báo trình duyệt (F-23); chữ trục biểu đồ co theo SVG (F-14); stepper ngang và hồ sơ thu gọn ở mobile (F-13); ô ngày `mm/dd/yyyy` (F-17); "?" bằng `title`, khối bị khóa bằng `pointer-events-none` (F-25); ô `k` ngoại lai gọi API từng phím (F-29); bộ nhớ đệm dùng chung cho các khối còn lại (F-19); đổi mật khẩu và xác thực khi đổi email (F-26); tài liệu `docs/pipeline.md`, `architecture.md`, `user-guide.md` rỗng (F-31).

### 6.3 Việc người dùng cần biết

- Thay đổi chưa commit và nằm lẫn với các thay đổi dở dang có sẵn (`OptimizePage.jsx`, `ResultsTab.jsx`, `CompanyProfile.jsx`, `LoginPage.jsx`, `report_service.py`… đã có sửa đổi trước đó). Cần xem `git diff` từng file trước khi commit.
- Backend cần chạy lại để nhận: `/api/activity` kiểm tra `days`, chặn bước 2 khi còn giá trị thiếu, lọc tệp gốc, `DELETE` kịch bản, kiểm tra tổng kịch bản, `steps` của dự án, `date_from/date_to/step_days`, ghi nhật ký fit. Worker cần khởi động lại để nhận sửa lỗi `model_id`.
- Dữ liệu thử ở mục 5.1 vẫn còn trong tài khoản. Kịch bản thử nay xóa được bằng nút Xóa mới ở Bước 6 (sau khi backend chạy lại).
- Phần giao diện chưa được xem bằng mắt (khung Browser ẩn): nên mở thử Bước 5, Bước 6 và bảng sửa dữ liệu trước khi commit.

## 7. Đề xuất (chưa làm, chờ quyết định)

Ba mục dưới đây theo chỉ đạo "ghi vào làm đề xuất, chưa làm vội". Mục thứ tư (thêm ngành mới) đã làm, nằm ở 6.1c.

### 7.1 Biên lợi nhuận gộp để tính mốc hòa vốn thật (F-12)

- **Vấn đề:** báo cáo tính ROI trên doanh thu, chưa trừ giá vốn. ROI 1,2 vẫn có thể lỗ nếu biên lợi nhuận gộp chỉ 40% (cần ROI > 2,5 mới hòa vốn). Hiện giao diện chỉ ghi chú câu này, chưa có số thật.
- **Đề xuất:** thêm trường tùy chọn "Biên lợi nhuận gộp (%)" vào Hồ sơ doanh nghiệp. Có giá trị thì báo cáo vẽ thêm vạch hòa vốn = 1 ÷ biên, và các kết luận ("thu về nhiều hơn chi") đổi thành "lãi / hòa vốn / lỗ" theo vạch này. Không có giá trị thì giữ như hiện nay. Mốc hòa vốn nên tính ở backend để báo cáo xuất và trang Tối ưu dùng cùng một quy tắc.
- **Việc cần làm:** cột mới trong bảng `organisations`, một ô trong form hồ sơ, `GET /api/fits/{id}` trả thêm `gross_margin`, vài dòng ở `ResultsTab.jsx` và `OptimizePage.jsx`. Cần quyết định: biên theo cả doanh nghiệp hay theo từng kênh/sản phẩm.

### 7.2 Kiểm tra độ hợp lý của kết quả ở backend (B-05)

- **Mục đích của việc kiểm tra:** chặn người dùng ra quyết định ngân sách từ con số mà mô hình đã sai về mặt logic. Ví dụ đã thấy trên dữ liệu thật: quảng cáo "tạo ra" 107% doanh thu, nghĩa là mô hình gán cả phần doanh thu nền (và cả phần âm) cho quảng cáo, nên ROI các kênh (3,6–11,9) bị thổi phồng. Chẩn đoán hội tụ (R-hat, ESS) không bắt được lỗi này vì chuỗi vẫn hội tụ, chỉ là mô hình sai cấu trúc.
- **Hiện trạng:** tôi mới thêm cảnh báo ở giao diện, chỉ trên tab Kết quả. Trang Tối ưu dùng cùng đường phản hồi nhưng chưa cảnh báo; API và bản xuất báo cáo sau này cũng sẽ không có.
- **Đề xuất:** `report_service` tính một danh sách `sanity_warnings` cho mỗi lần fit (đóng góp quảng cáo > 100%, phần nền âm, ROI vượt ngưỡng vô lý như > 50, kênh có đóng góp âm) và trả trong `GET /api/fits/{id}`. Giao diện hiện cảnh báo ở Bước 5 và Bước 6 từ cùng một nguồn. **Không chặn** cứng, chỉ gắn nhãn và ẩn các kết luận "thu về nhiều hơn chi" khi có cảnh báo. Ngưỡng đặt trong `configs/` theo quy ước dự án.
- **Cần quyết định:** các ngưỡng cụ thể; có cho người dùng xác nhận "vẫn dùng" như cơ chế chẩn đoán hiện có hay không.

### 7.3 Vai trò admin cho cài đặt hệ thống (B-11)

- **Vấn đề:** nhóm "Hệ thống" (số lần fit song song, thông báo, định dạng số) dùng chung toàn hệ thống nhưng tài khoản nào cũng sửa được; hệ thống chưa có khái niệm admin.
- **Đề xuất:** thêm cột `role` (`user` | `admin`) vào bảng người dùng; hàm `require_admin` ở `src/api/errors.py`; `PUT /api/settings/system` yêu cầu admin (trả 403 với thông báo tiếng Việt); `GET` trả thêm `can_edit` để giao diện khóa nhóm "Hệ thống" cho người thường và ghi "Chỉ quản trị viên được đổi". Cách gán admin đầu tiên: biến môi trường `MMM_ADMIN_EMAILS` hoặc lệnh trong `scripts/`.
- **Làm kèm được khi có admin:** duyệt danh mục ngành (đổi tên, gộp ngành trùng như "Apparrel" và "Apparel"), vì danh mục ngành dùng chung và hiện bất kỳ người dùng nào cũng thêm được; xem toàn bộ nhật ký.
- **Trong lúc chờ:** giữ hành vi hiện tại, nhưng giao diện đã ghi rõ phần này ảnh hưởng mọi tài khoản.
