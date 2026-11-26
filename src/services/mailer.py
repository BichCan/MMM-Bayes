from __future__ import annotations

import logging
import os
import smtplib
import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid

logger = logging.getLogger(__name__)

BACKENDS = ("console", "smtp")
SECURITY_MODES = ("starttls", "ssl", "none")
DEFAULT_BACKEND = "console"
DEFAULT_SMTP_PORT = 587
DEFAULT_SECURITY = "starttls"
DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_APP_BASE_URL = "http://127.0.0.1:5173"
DEFAULT_MAIL_FROM = "BayesMix <no-reply@localhost>"


@dataclass(frozen=True)
class MailSettings:
    backend: str = DEFAULT_BACKEND
    mail_from: str = DEFAULT_MAIL_FROM
    smtp_host: str = ""
    smtp_port: int = DEFAULT_SMTP_PORT
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_security: str = DEFAULT_SECURITY
    smtp_timeout: float = DEFAULT_TIMEOUT_SECONDS
    app_base_url: str = DEFAULT_APP_BASE_URL


@dataclass(frozen=True)
class OutgoingMail:
    to: str
    subject: str
    text: str
    html: str | None = None


class MailConfigError(ValueError):
    pass


def _int(value: str, default: int) -> int:
    try:
        number = int(value.strip())
    except (AttributeError, ValueError):
        return default
    return number if number > 0 else default


def _float(value: str, default: float) -> float:
    try:
        number = float(value.strip())
    except (AttributeError, ValueError):
        return default
    return number if number > 0 else default


def settings_from_env(env: Mapping[str, str] | None = None) -> MailSettings:
    env = os.environ if env is None else env

    def get(name: str, default: str = "") -> str:
        return str(env.get(name, "") or "").strip() or default

    return MailSettings(
        backend=get("MAIL_BACKEND", DEFAULT_BACKEND).lower(),
        mail_from=get("MAIL_FROM", DEFAULT_MAIL_FROM),
        smtp_host=get("SMTP_HOST"),
        smtp_port=_int(get("SMTP_PORT"), DEFAULT_SMTP_PORT),
        smtp_username=get("SMTP_USERNAME"),
        smtp_password=str(env.get("SMTP_PASSWORD", "") or ""),
        smtp_security=get("SMTP_SECURITY", DEFAULT_SECURITY).lower(),
        smtp_timeout=_float(get("SMTP_TIMEOUT"), DEFAULT_TIMEOUT_SECONDS),
        app_base_url=get("APP_BASE_URL", DEFAULT_APP_BASE_URL).rstrip("/"),
    )


def config_errors(settings: MailSettings) -> list[str]:
    if settings.backend not in BACKENDS:
        return [f"MAIL_BACKEND must be one of {', '.join(BACKENDS)} (got {settings.backend!r})."]
    if settings.backend != "smtp":
        return []
    problems = []
    if not settings.smtp_host:
        problems.append("SMTP_HOST is required when MAIL_BACKEND=smtp.")
    if settings.smtp_security not in SECURITY_MODES:
        problems.append(f"SMTP_SECURITY must be one of {', '.join(SECURITY_MODES)}.")
    if bool(settings.smtp_username) != bool(settings.smtp_password):
        problems.append("Set both SMTP_USERNAME and SMTP_PASSWORD, or neither.")
    if "@" not in settings.mail_from:
        problems.append("MAIL_FROM must contain an email address.")
    return problems


def app_link(path: str, settings: MailSettings | None = None) -> str:
    base = (settings or settings_from_env()).app_base_url
    return f"{base}/{path.lstrip('/')}"


def build_message(mail: OutgoingMail, sender: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = mail.to
    message["Subject"] = mail.subject
    domain = sender.rsplit("@", 1)[-1].strip(" >") or None
    message["Message-ID"] = make_msgid(domain=domain)
    message.set_content(mail.text)
    if mail.html:
        message.add_alternative(mail.html, subtype="html")
    return message


def _send_console(mail: OutgoingMail) -> None:
    logger.info("Email (console) to %s | Subject: %s\n%s", mail.to, mail.subject, mail.text)


def _send_smtp(message: EmailMessage, settings: MailSettings) -> None:
    if settings.smtp_security == "ssl":
        client: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout,
            context=ssl.create_default_context(),
        )
    else:
        client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout)
    with client:
        if settings.smtp_security == "starttls":
            client.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(message)


def send(mail: OutgoingMail, settings: MailSettings | None = None) -> bool:
    settings = settings or settings_from_env()
    problems = config_errors(settings)
    if problems:
        logger.error("Email to %s not sent, mail settings invalid: %s", mail.to, " ".join(problems))
        return False
    if settings.backend == "console":
        _send_console(mail)
        return True
    try:
        _send_smtp(build_message(mail, settings.mail_from), settings)
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("Email to %s via %s:%s failed: %s: %s", mail.to, settings.smtp_host,
                     settings.smtp_port, type(exc).__name__, exc)
        return False
    logger.info("Email sent to %s via SMTP (%s)", mail.to, mail.subject)
    return True


def log_config_problems(settings: MailSettings | None = None) -> None:
    problems = config_errors(settings or settings_from_env())
    if problems:
        logger.error("Mail settings invalid, emails will not be sent: %s", " ".join(problems))
