# Lưu trữ tệp

Cơ sở dữ liệu chỉ giữ metadata (tên, kích thước, SHA-256, số dòng, khoảng ngày…) và `storage_key`. Nội dung tệp nằm sau `src/services/file_storage.py`; chọn nơi lưu bằng biến `FILE_STORAGE`.

| `FILE_STORAGE` | Nơi lưu | Dùng khi |
| --- | --- | --- |
| `local` (mặc định) | `storage/uploads/` (hoặc `UPLOAD_DIR`) | Phát triển trên máy |
| `r2` | Bucket Cloudflare R2 | Triển khai thật |
| `s3` | Bucket chuẩn S3 khác (AWS S3, MinIO, Backblaze B2) | Thay R2 nếu cần |

Những gì được lưu: tệp người dùng tải lên (CSV, Excel), các bản dữ liệu đã sửa (`.parquet`) và kết quả fit (`model_artifacts`: chẩn đoán JSON, trace `.nc`). Cả API lẫn worker đều đọc và ghi qua cùng một kho, nên khi dùng R2, API và worker có thể chạy trên hai máy khác nhau.

## Khóa và đường dẫn

- Khóa có dạng `user_<id>/<12 ký tự ngẫu nhiên>_<tên tệp đã làm sạch>`, không đổi khi chuyển kho.
- Trên bucket, đối tượng nằm ở `<STORAGE_PREFIX>/<khóa>`. Prefix cho phép dùng chung một bucket cho nhiều môi trường (ví dụ `prod`, `staging`).
- `datasets.storage_backend` ghi kho đang giữ tệp. `datasets.file_path` chỉ để hiển thị: đường dẫn tệp khi dùng `local`, hoặc `r2://<bucket>/<đối tượng>` khi dùng R2.
- Khóa chứa `..`, bắt đầu bằng `/` hoặc có `\` đều bị từ chối.
- Bucket để **riêng tư**: tệp chỉ đi qua backend, không có liên kết công khai.

## Thiết lập Cloudflare R2

1. Cloudflare dashboard → **R2** → **Create bucket** (ví dụ `mmm-data`). Không bật Public access.
2. **R2 → Manage R2 API Tokens → Create API token**, quyền **Object Read & Write**, giới hạn vào bucket vừa tạo. Ghi lại *Access Key ID* và *Secret Access Key* (chỉ hiện một lần).
3. Lấy **Account ID** ở trang tổng quan R2.
4. Đặt biến môi trường cho **cả API lẫn worker** (trong `.env` hoặc trên nền tảng triển khai):

   ```
   FILE_STORAGE=r2
   R2_ACCOUNT_ID=<account id>
   STORAGE_BUCKET=mmm-data
   STORAGE_ACCESS_KEY_ID=<access key id>
   STORAGE_SECRET_ACCESS_KEY=<secret access key>
   STORAGE_PREFIX=prod          # tùy chọn
   ```

   Với kho chuẩn S3 khác: `FILE_STORAGE=s3`, thay `R2_ACCOUNT_ID` bằng `STORAGE_ENDPOINT_URL` và đặt `STORAGE_REGION` nếu kho yêu cầu (mặc định `auto`).

5. Thiếu biến nào thì lần đầu ghi hoặc đọc tệp sẽ báo lỗi `StorageConfigError` kèm tên các biến còn thiếu.

## Chuyển tệp cũ lên R2

Script `scripts/migrate_storage.py` chép mọi khóa mà DB biết (`datasets.storage_key` của các dòng còn `local`, và `model_artifacts.path`) lên bucket, giữ nguyên khóa, kiểm tra kích thước sau khi chép, rồi cập nhật `storage_backend` và `file_path` của `datasets`.

```
uv run python scripts/migrate_storage.py            # chạy thử: chỉ liệt kê, không đổi gì
uv run python scripts/migrate_storage.py --apply    # chép thật và cập nhật DB
```

- Đối tượng đã có trên bucket với cùng kích thước sẽ được bỏ qua, nên chạy lại sau khi bị ngắt là an toàn.
- Script không xóa tệp cục bộ. Sau khi chuyển `FILE_STORAGE=r2` và kiểm tra web mở được dữ liệu cũ, bạn tự xóa `storage/uploads`.
- Thứ tự gợi ý: dừng worker → chạy `--apply` → đặt `FILE_STORAGE=r2` cho API và worker → khởi động lại → mở một dự án cũ để kiểm tra.
- Script trả mã 1 nếu có tệp chép lỗi, 2 nếu thiếu cấu hình bucket.
