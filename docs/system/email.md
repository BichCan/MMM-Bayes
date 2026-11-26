# Gửi email: xác minh email và quên mật khẩu

Backend gửi hai loại thư (tiếng Việt, có bản văn bản thuần và bản HTML đơn giản):

- **Xác minh email**: khi đăng ký, khi đổi email trong Cài đặt và khi người dùng bấm "Gửi lại". Liên kết `{APP_BASE_URL}/verify-email?token=...`, hạn 24 giờ.
- **Đặt lại mật khẩu**: khi gửi yêu cầu ở trang Quên mật khẩu. Liên kết `{APP_BASE_URL}/reset-password?token=...`, hạn 30 phút.

Mã nguồn: `src/services/mailer.py` (cấu hình, gửi), `src/services/account_emails.py` (nội dung thư), `src/services/email_auth_service.py` (token, luồng), `src/api/account_email.py` (endpoint). Đặc tả endpoint ở `docs/system/api-spec.md`.

## Cấu hình

Đặt trong `.env` (mẫu ở `.env.example`) hoặc biến môi trường:

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `MAIL_BACKEND` | `console` | `console`: không gửi gì, ghi người nhận, tiêu đề và nội dung (kể cả liên kết) vào log. `smtp`: gửi thật qua SMTP |
| `MAIL_FROM` | `BayesMix <no-reply@localhost>` | Người gửi. Với SMTP phải là địa chỉ nhà cung cấp cho phép gửi |
| `SMTP_HOST` | (trống) | Bắt buộc khi `MAIL_BACKEND=smtp` |
| `SMTP_PORT` | `587` | `587` cho STARTTLS, `465` cho SSL |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | (trống) | Đặt cả hai hoặc bỏ cả hai |
| `SMTP_SECURITY` | `starttls` | `starttls`, `ssl` hoặc `none` (chỉ dùng cho máy chủ thử trong mạng nội bộ) |
| `SMTP_TIMEOUT` | `10` | Giây chờ tối đa khi kết nối SMTP |
| `APP_BASE_URL` | `http://127.0.0.1:5173` | Địa chỉ giao diện web, dùng để tạo liên kết trong thư (bỏ dấu `/` cuối) |
| `PASSWORD_RESET_TTL_SECONDS` | `1800` | Hạn liên kết đặt lại mật khẩu |
| `VERIFY_EMAIL_TTL_SECONDS` | `86400` | Hạn liên kết xác minh email |

Cấu hình SMTP sai (thiếu `SMTP_HOST`, `SMTP_SECURITY` lạ, chỉ có tên đăng nhập mà thiếu mật khẩu…) không làm API dừng: lỗi được ghi vào log khi khởi động và mỗi lần định gửi thư, thư không được gửi. Mật khẩu SMTP và token không bao giờ được ghi vào log ở chế độ `smtp`.

### Khi phát triển: chế độ console

Để mặc định `MAIL_BACKEND=console`. Thư hiện trong cửa sổ chạy `uvicorn` (logger `src.services.mailer`), chép liên kết trong đó mở trên trình duyệt để thử luồng xác minh hoặc đặt lại mật khẩu. Chế độ này ghi cả token vào log nên **không dùng trên máy chủ thật**.

### Gmail (mật khẩu ứng dụng)

Cần bật xác minh 2 bước cho tài khoản Google, rồi tạo mật khẩu ứng dụng ở https://myaccount.google.com/apppasswords (16 ký tự).

```
MAIL_BACKEND=smtp
MAIL_FROM=BayesMix <ten.ban@gmail.com>
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=ten.ban@gmail.com
SMTP_PASSWORD=<mật khẩu ứng dụng 16 ký tự>
APP_BASE_URL=http://127.0.0.1:5173
```

Gmail giới hạn khoảng 500 thư/ngày và có thể đưa thư vào Spam; hợp cho thử nghiệm, không hợp cho sản phẩm thật.

### Resend (SMTP)

Xác minh tên miền gửi trong trang Resend, tạo API key, rồi:

```
MAIL_BACKEND=smtp
MAIL_FROM=BayesMix <no-reply@ten-mien-cua-ban.vn>
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=resend
SMTP_PASSWORD=<API key của Resend, bắt đầu bằng re_>
APP_BASE_URL=https://app.ten-mien-cua-ban.vn
```

Có thể dùng `SMTP_PORT=465` với `SMTP_SECURITY=ssl`. `MAIL_FROM` phải thuộc tên miền đã xác minh.

### `APP_BASE_URL`

Liên kết trong thư trỏ tới giao diện (React), không phải API. Khi chạy dev bằng Vite là `http://127.0.0.1:5173`; khi triển khai, đặt địa chỉ HTTPS công khai của trang web. Giao diện cần có trang `/verify-email` và `/reset-password` đọc `token` trên URL rồi gọi API.

## Cách hoạt động

- **Token**: `secrets.token_urlsafe(32)`, chỉ nằm trong liên kết; bảng `auth_tokens` chỉ lưu SHA-256 (`token_hash`). Mỗi token dùng một lần (`used_at`), đánh dấu đã dùng bằng một câu `UPDATE ... WHERE used_at IS NULL RETURNING` nên hai lần bấm cùng lúc chỉ một lần thành công. Tạo token mới vô hiệu các token chưa dùng cùng loại của người đó (chỉ liên kết mới nhất còn dùng được). Token của tài khoản bị khóa không dùng được.
- **Gửi sau khi trả lời**: thư được gửi bằng `BackgroundTasks` của FastAPI sau khi phản hồi đã trả, kể cả việc tra tài khoản theo email, nên thời gian phản hồi không cho biết email có tài khoản hay không. Lỗi gửi chỉ ghi log, không trả cho giao diện.
- **Quên mật khẩu**: `POST /api/auth/password-reset` luôn trả `200 {"ok": true}`. Email không có tài khoản thì không gửi gì. Đặt mật khẩu mới (`/confirm`) dùng cùng luật độ dài như đăng ký (12–128 ký tự), đánh dấu email đã xác minh (người dùng đã mở được thư), vô hiệu các liên kết đặt lại khác, xóa khóa đăng nhập sai của email đó và ghi nhật ký `password_reset`. Không tự đăng nhập; các phiên đăng nhập cũ (cookie) vẫn còn hiệu lực đến khi hết hạn.
- **Xác minh email**: không cần đăng nhập. Đổi email ở Cài đặt đặt lại `is_verified = false`, vô hiệu liên kết xác minh cũ (gửi tới email cũ) và gửi thư mới tới email mới. `isVerified` có trong `user` của `/api/auth/me`, đăng nhập và đăng ký. Hiện chưa endpoint nào chặn tài khoản chưa xác minh.

## Giới hạn

Bộ đếm nằm trong bộ nhớ của từng tiến trình API (như giới hạn đăng nhập, xem `src/services/rate_limit.py`):

| Hành động | Giới hạn mặc định | Vượt giới hạn | Biến môi trường |
| --- | --- | --- | --- |
| Quên mật khẩu, theo email | 3 lần / 15 phút | Vẫn `200 {"ok": true}` nhưng không gửi (không lộ email có tài khoản) | `PASSWORD_RESET_MAX_PER_EMAIL`, `PASSWORD_RESET_WINDOW_SECONDS` |
| Quên mật khẩu, theo IP | 20 lần / 15 phút | `429` kèm `Retry-After` | `PASSWORD_RESET_MAX_PER_IP`, `PASSWORD_RESET_WINDOW_SECONDS` |
| Gửi lại email xác minh, theo tài khoản | 1 lần / 60 giây và 5 lần / giờ | `429` kèm `Retry-After` | `VERIFY_RESEND_INTERVAL_SECONDS`, `VERIFY_RESEND_MAX_PER_HOUR` |

Thư xác minh gửi tự động khi đăng ký hoặc đổi email không tính vào giới hạn gửi lại.
