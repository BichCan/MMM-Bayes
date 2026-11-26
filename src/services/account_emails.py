from __future__ import annotations

from html import escape

from src.services.mailer import OutgoingMail

PRODUCT_NAME = "BayesMix"


def _greeting(full_name: str | None) -> str:
    name = (full_name or "").strip()
    return f"Xin chào {name}," if name else "Xin chào,"


def _html(greeting: str, intro: str, link: str, button: str, outro: str) -> str:
    safe_link = escape(link, quote=True)
    return (
        '<!doctype html><html lang="vi"><body style="font-family:Arial,sans-serif;color:#1f2937;line-height:1.5">'
        f"<p>{escape(greeting)}</p>"
        f"<p>{escape(intro)}</p>"
        f'<p><a href="{safe_link}" style="display:inline-block;padding:10px 18px;background:#2563eb;'
        f'color:#ffffff;text-decoration:none;border-radius:6px">{escape(button)}</a></p>'
        f'<p style="font-size:13px;color:#6b7280">Nếu nút không mở được, hãy chép liên kết sau vào trình duyệt:<br>'
        f'<a href="{safe_link}">{safe_link}</a></p>'
        f'<p style="font-size:13px;color:#6b7280">{escape(outro)}</p>'
        f"<p>{escape(PRODUCT_NAME)}</p></body></html>"
    )


def verification_email(to: str, full_name: str | None, link: str, ttl_hours: int) -> OutgoingMail:
    greeting = _greeting(full_name)
    intro = f"Hãy xác minh địa chỉ email này cho tài khoản {PRODUCT_NAME} của bạn."
    outro = (f"Liên kết có hiệu lực trong {ttl_hours} giờ và chỉ dùng được một lần. "
             "Nếu bạn không tạo tài khoản hay đổi email, hãy bỏ qua thư này.")
    text = f"{greeting}\n\n{intro}\n\nMở liên kết sau để xác minh:\n{link}\n\n{outro}\n\n{PRODUCT_NAME}\n"
    return OutgoingMail(to=to, subject=f"Xác minh email cho {PRODUCT_NAME}", text=text,
                        html=_html(greeting, intro, link, "Xác minh email", outro))


def password_reset_email(to: str, full_name: str | None, link: str, ttl_minutes: int) -> OutgoingMail:
    greeting = _greeting(full_name)
    intro = f"Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản {PRODUCT_NAME} gắn với email này."
    outro = (f"Liên kết có hiệu lực trong {ttl_minutes} phút và chỉ dùng được một lần. "
             "Nếu bạn không yêu cầu, hãy bỏ qua thư này; mật khẩu hiện tại vẫn giữ nguyên.")
    text = f"{greeting}\n\n{intro}\n\nMở liên kết sau để đặt mật khẩu mới:\n{link}\n\n{outro}\n\n{PRODUCT_NAME}\n"
    return OutgoingMail(to=to, subject=f"Đặt lại mật khẩu {PRODUCT_NAME}", text=text,
                        html=_html(greeting, intro, link, "Đặt mật khẩu mới", outro))
