from __future__ import annotations

import math
import os
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

DEFAULT_MAX_FAILURES = 5
DEFAULT_MAX_FAILURES_PER_IP = 30
DEFAULT_WINDOW_SECONDS = 15 * 60
SWEEP_THRESHOLD = 10_000
TRUE_VALUES = {"1", "true", "yes"}

Clock = Callable[[], float]


class SlidingWindow:
    def __init__(self, max_failures: int, window_seconds: float, clock: Clock = time.monotonic) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._clock = clock
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def retry_after(self, key: str) -> float:
        with self._lock:
            now = self._clock()
            events = self._prune(key, now)
            if len(events) < self.max_failures:
                return 0.0
            unblock_at = events[len(events) - self.max_failures] + self.window_seconds
            return max(unblock_at - now, 0.0)

    def add_failure(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            if len(self._events) >= SWEEP_THRESHOLD:
                self._sweep(now)
            self._prune(key, now).append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def _prune(self, key: str, now: float) -> deque[float]:
        events = self._events.setdefault(key, deque())
        while events and events[0] <= now - self.window_seconds:
            events.popleft()
        return events

    def _sweep(self, now: float) -> None:
        for key in list(self._events):
            if not self._prune(key, now):
                del self._events[key]


@dataclass(frozen=True)
class LimiterSettings:
    max_failures: int = DEFAULT_MAX_FAILURES
    max_failures_per_ip: int = DEFAULT_MAX_FAILURES_PER_IP
    window_seconds: int = DEFAULT_WINDOW_SECONDS


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    try:
        value = int(str(env.get(name, "")).strip())
    except ValueError:
        return default
    return value if value >= 1 else default


def settings_from_env(env: Mapping[str, str] | None = None) -> LimiterSettings:
    env = os.environ if env is None else env
    return LimiterSettings(
        max_failures=_positive_int(env, "LOGIN_MAX_FAILURES", DEFAULT_MAX_FAILURES),
        max_failures_per_ip=_positive_int(env, "LOGIN_MAX_FAILURES_PER_IP", DEFAULT_MAX_FAILURES_PER_IP),
        window_seconds=_positive_int(env, "LOGIN_WINDOW_SECONDS", DEFAULT_WINDOW_SECONDS),
    )


class LoginRateLimiter:
    def __init__(self, settings: LimiterSettings | None = None, clock: Clock = time.monotonic) -> None:
        s = settings or LimiterSettings()
        self.by_account = SlidingWindow(s.max_failures, s.window_seconds, clock)
        self.by_ip = SlidingWindow(s.max_failures_per_ip, s.window_seconds, clock)

    def login_retry_after(self, email: str, ip: str) -> float:
        return max(self.by_account.retry_after(f"email:{email}"), self.by_ip.retry_after(f"ip:{ip}"))

    def record_login_failure(self, email: str, ip: str) -> None:
        self.by_account.add_failure(f"email:{email}")
        self.by_ip.add_failure(f"ip:{ip}")

    def record_login_success(self, email: str) -> None:
        self.by_account.clear(f"email:{email}")

    def password_retry_after(self, user_id: int) -> float:
        return self.by_account.retry_after(f"user:{user_id}")

    def record_password_failure(self, user_id: int) -> None:
        self.by_account.add_failure(f"user:{user_id}")

    def record_password_success(self, user_id: int) -> None:
        self.by_account.clear(f"user:{user_id}")


def retry_after_seconds(wait: float) -> int:
    return max(1, math.ceil(wait))


def blocked_message(wait: float) -> str:
    minutes = max(1, math.ceil(wait / 60))
    return f"Bạn đã nhập sai quá nhiều lần. Hãy thử lại sau {minutes} phút."


def client_ip(request: Any, env: Mapping[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    if str(env.get("TRUST_PROXY", "")).strip().lower() in TRUE_VALUES:
        forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if forwarded:
            return forwarded
    client = getattr(request, "client", None)
    return getattr(client, "host", None) or "unknown"


limiter = LoginRateLimiter(settings_from_env())


@dataclass(frozen=True)
class EmailLimitSettings:
    reset_per_email: int = 3
    reset_per_ip: int = 20
    reset_window_seconds: int = 15 * 60
    resend_interval_seconds: int = 60
    resend_per_hour: int = 5


def email_limit_settings_from_env(env: Mapping[str, str] | None = None) -> EmailLimitSettings:
    env = os.environ if env is None else env
    d = EmailLimitSettings()
    return EmailLimitSettings(
        reset_per_email=_positive_int(env, "PASSWORD_RESET_MAX_PER_EMAIL", d.reset_per_email),
        reset_per_ip=_positive_int(env, "PASSWORD_RESET_MAX_PER_IP", d.reset_per_ip),
        reset_window_seconds=_positive_int(env, "PASSWORD_RESET_WINDOW_SECONDS", d.reset_window_seconds),
        resend_interval_seconds=_positive_int(env, "VERIFY_RESEND_INTERVAL_SECONDS", d.resend_interval_seconds),
        resend_per_hour=_positive_int(env, "VERIFY_RESEND_MAX_PER_HOUR", d.resend_per_hour),
    )


class EmailRequestLimiter:
    def __init__(self, settings: EmailLimitSettings | None = None, clock: Clock = time.monotonic) -> None:
        s = settings or EmailLimitSettings()
        self.reset_by_email = SlidingWindow(s.reset_per_email, s.reset_window_seconds, clock)
        self.reset_by_ip = SlidingWindow(s.reset_per_ip, s.reset_window_seconds, clock)
        self.resend_short = SlidingWindow(1, s.resend_interval_seconds, clock)
        self.resend_hourly = SlidingWindow(s.resend_per_hour, 60 * 60, clock)

    @staticmethod
    def _take(window: SlidingWindow, key: str) -> float:
        wait = window.retry_after(key)
        if wait <= 0:
            window.add_failure(key)
        return wait

    def take_reset_ip(self, ip: str) -> float:
        return self._take(self.reset_by_ip, f"ip:{ip}")

    def take_reset_email(self, email: str) -> float:
        return self._take(self.reset_by_email, f"email:{email}")

    def take_resend(self, user_id: int) -> float:
        key = f"user:{user_id}"
        wait = max(self.resend_short.retry_after(key), self.resend_hourly.retry_after(key))
        if wait <= 0:
            self.resend_short.add_failure(key)
            self.resend_hourly.add_failure(key)
        return wait


def too_many_requests_message(wait: float) -> str:
    if wait < 60:
        return f"Bạn đã gửi quá nhiều yêu cầu. Hãy thử lại sau {retry_after_seconds(wait)} giây."
    return f"Bạn đã gửi quá nhiều yêu cầu. Hãy thử lại sau {max(1, math.ceil(wait / 60))} phút."


email_limiter = EmailRequestLimiter(email_limit_settings_from_env())
