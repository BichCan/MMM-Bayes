from __future__ import annotations

import logging

import pytest

from src.services import account_emails, mailer
from src.services.mailer import MailSettings, OutgoingMail

MAIL = OutgoingMail(to="a@b.co", subject="Chủ đề", text="Nội dung https://x/y?token=abc", html="<p>Nội dung</p>")
SMTP = MailSettings(backend="smtp", mail_from="BayesMix <no-reply@example.com>", smtp_host="smtp.example.com",
                    smtp_username="user", smtp_password="s3cret-pass")


class FakeSMTP:
    instances: list["FakeSMTP"] = []
    fail_on: str | None = None

    def __init__(self, host, port, timeout=None, context=None) -> None:
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.calls: list[tuple] = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.calls.append(("quit",))
        return False

    def _record(self, name, *args):
        if FakeSMTP.fail_on == name:
            import smtplib
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")
        self.calls.append((name, *args))

    def starttls(self, context=None):
        self._record("starttls")

    def login(self, user, password):
        self._record("login", user, password)

    def send_message(self, message):
        self._record("send_message", message)


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.instances, FakeSMTP.fail_on = [], None
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def test_settings_defaults_and_overrides():
    assert mailer.settings_from_env({}) == MailSettings()
    s = mailer.settings_from_env({
        "MAIL_BACKEND": "SMTP", "SMTP_PORT": "465", "SMTP_SECURITY": "ssl", "SMTP_TIMEOUT": "abc",
        "APP_BASE_URL": "https://app.example.com/", "SMTP_HOST": " smtp.x ",
    })
    assert (s.backend, s.smtp_port, s.smtp_security, s.smtp_timeout) == ("smtp", 465, "ssl", 10.0)
    assert (s.app_base_url, s.smtp_host) == ("https://app.example.com", "smtp.x")


def test_app_link_joins_base_without_double_slash():
    s = MailSettings(app_base_url="https://app.example.com")
    assert mailer.app_link("/reset-password?token=t", s) == "https://app.example.com/reset-password?token=t"


@pytest.mark.parametrize("settings, fragment", [
    (MailSettings(backend="pigeon"), "MAIL_BACKEND"),
    (MailSettings(backend="smtp"), "SMTP_HOST"),
    (MailSettings(backend="smtp", smtp_host="h", smtp_security="tls"), "SMTP_SECURITY"),
    (MailSettings(backend="smtp", smtp_host="h", smtp_username="u"), "SMTP_PASSWORD"),
    (MailSettings(backend="smtp", smtp_host="h", mail_from="nobody"), "MAIL_FROM"),
])
def test_config_errors(settings, fragment):
    assert any(fragment in p for p in mailer.config_errors(settings))


def test_valid_configs_have_no_errors():
    assert mailer.config_errors(MailSettings()) == []
    assert mailer.config_errors(SMTP) == []


def test_console_backend_logs_and_does_not_connect(smtp, caplog):
    with caplog.at_level(logging.INFO, logger="src.services.mailer"):
        assert mailer.send(MAIL, MailSettings()) is True
    assert smtp.instances == []
    assert "a@b.co" in caplog.text and "Chủ đề" in caplog.text and "token=abc" in caplog.text


def test_smtp_starttls_logs_in_and_sends_multipart(smtp):
    assert mailer.send(MAIL, SMTP) is True
    (client,) = smtp.instances
    assert (client.host, client.port, client.timeout) == ("smtp.example.com", 587, 10.0)
    names = [c[0] for c in client.calls]
    assert names == ["starttls", "login", "send_message", "quit"]
    message = client.calls[2][1]
    assert message["To"] == "a@b.co" and message["Subject"] == "Chủ đề"
    assert message.get_content_type() == "multipart/alternative"
    assert [p.get_content_type() for p in message.iter_parts()] == ["text/plain", "text/html"]


def test_smtp_ssl_and_none_modes(smtp):
    mailer.send(MAIL, MailSettings(**{**SMTP.__dict__, "smtp_security": "ssl", "smtp_port": 465}))
    assert smtp.instances[-1].context is not None
    assert "starttls" not in [c[0] for c in smtp.instances[-1].calls]
    mailer.send(MAIL, MailSettings(**{**SMTP.__dict__, "smtp_security": "none", "smtp_username": "", "smtp_password": ""}))
    assert [c[0] for c in smtp.instances[-1].calls] == ["send_message", "quit"]


def test_smtp_failure_is_logged_not_raised_and_hides_password(smtp, caplog):
    smtp.fail_on = "login"
    with caplog.at_level(logging.INFO, logger="src.services.mailer"):
        assert mailer.send(MAIL, SMTP) is False
    assert "SMTPAuthenticationError" in caplog.text
    assert "s3cret-pass" not in caplog.text and "token=abc" not in caplog.text


def test_invalid_config_is_logged_not_raised(smtp, caplog):
    with caplog.at_level(logging.ERROR, logger="src.services.mailer"):
        assert mailer.send(MAIL, MailSettings(backend="smtp")) is False
    assert "SMTP_HOST" in caplog.text and smtp.instances == []


def test_templates_escape_name_and_include_link():
    link = "https://app.example.com/verify-email?token=a&b"
    mail = account_emails.verification_email("a@b.co", "<script>x</script>", link, 24)
    assert "<script>" not in mail.html and "&lt;script&gt;" in mail.html
    assert link in mail.text and "https://app.example.com/verify-email?token=a&amp;b" in mail.html
    assert "24 giờ" in mail.text
    reset = account_emails.password_reset_email("a@b.co", None, "https://x/reset-password?token=t", 30)
    assert reset.text.startswith("Xin chào,") and "30 phút" in reset.text and "Đặt lại" in reset.subject
