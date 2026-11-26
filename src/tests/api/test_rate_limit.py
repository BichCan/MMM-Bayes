from __future__ import annotations

import pytest

from src.services import rate_limit
from src.services.rate_limit import LimiterSettings, LoginRateLimiter, SlidingWindow


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeClient:
    def __init__(self, host: str | None) -> None:
        self.host = host


class FakeRequest:
    def __init__(self, host: str | None = "10.0.0.1", headers: dict | None = None) -> None:
        self.client = FakeClient(host)
        self.headers = headers or {}


def test_blocks_after_max_failures_and_reports_wait():
    clock = Clock()
    window = SlidingWindow(3, 900, clock)
    for _ in range(2):
        window.add_failure("k")
        clock.now += 10
    assert window.retry_after("k") == 0
    window.add_failure("k")
    assert window.retry_after("k") == pytest.approx(880)


def test_unblocks_when_oldest_failure_leaves_window():
    clock = Clock()
    window = SlidingWindow(2, 60, clock)
    window.add_failure("k")
    clock.now += 30
    window.add_failure("k")
    assert window.retry_after("k") == pytest.approx(30)
    clock.now += 30
    assert window.retry_after("k") == 0


def test_keys_are_independent_and_clear_resets():
    window = SlidingWindow(1, 60, Clock())
    window.add_failure("a")
    assert window.retry_after("a") > 0
    assert window.retry_after("b") == 0
    window.clear("a")
    assert window.retry_after("a") == 0


def test_login_success_clears_email_failures_but_not_ip():
    limiter = LoginRateLimiter(LimiterSettings(max_failures=2, max_failures_per_ip=3, window_seconds=900), Clock())
    limiter.record_login_failure("a@b.co", "1.1.1.1")
    limiter.record_login_failure("a@b.co", "1.1.1.1")
    assert limiter.login_retry_after("a@b.co", "2.2.2.2") > 0
    limiter.record_login_success("a@b.co")
    assert limiter.login_retry_after("a@b.co", "2.2.2.2") == 0
    limiter.record_login_failure("x@b.co", "1.1.1.1")
    assert limiter.login_retry_after("new@b.co", "1.1.1.1") > 0


def test_per_ip_limit_blocks_other_emails():
    limiter = LoginRateLimiter(LimiterSettings(max_failures=5, max_failures_per_ip=3, window_seconds=900), Clock())
    for i in range(3):
        limiter.record_login_failure(f"u{i}@b.co", "9.9.9.9")
    assert limiter.login_retry_after("other@b.co", "9.9.9.9") > 0
    assert limiter.login_retry_after("other@b.co", "8.8.8.8") == 0


def test_password_failures_are_keyed_by_user_id():
    limiter = LoginRateLimiter(LimiterSettings(max_failures=2), Clock())
    limiter.record_password_failure(7)
    limiter.record_password_failure(7)
    assert limiter.password_retry_after(7) > 0
    assert limiter.password_retry_after(8) == 0
    limiter.record_password_success(7)
    assert limiter.password_retry_after(7) == 0


@pytest.mark.parametrize("wait, minutes, seconds", [(0.2, 1, 1), (59, 1, 59), (61, 2, 61), (900, 15, 900)])
def test_message_and_retry_after(wait, minutes, seconds):
    assert rate_limit.blocked_message(wait) == f"Bạn đã nhập sai quá nhiều lần. Hãy thử lại sau {minutes} phút."
    assert rate_limit.retry_after_seconds(wait) == seconds


def test_settings_from_env_defaults_and_overrides():
    assert rate_limit.settings_from_env({}) == LimiterSettings(5, 30, 900)
    env = {"LOGIN_MAX_FAILURES": "3", "LOGIN_MAX_FAILURES_PER_IP": "abc", "LOGIN_WINDOW_SECONDS": "0"}
    assert rate_limit.settings_from_env(env) == LimiterSettings(3, 30, 900)


def test_client_ip_ignores_forwarded_for_without_trust_proxy():
    request = FakeRequest("10.0.0.1", {"x-forwarded-for": "203.0.113.5, 10.0.0.2"})
    assert rate_limit.client_ip(request, {}) == "10.0.0.1"
    assert rate_limit.client_ip(request, {"TRUST_PROXY": "false"}) == "10.0.0.1"


@pytest.mark.parametrize("flag", ["1", "true", "YES"])
def test_client_ip_uses_first_forwarded_entry_with_trust_proxy(flag):
    request = FakeRequest("10.0.0.1", {"x-forwarded-for": " 203.0.113.5 , 10.0.0.2"})
    assert rate_limit.client_ip(request, {"TRUST_PROXY": flag}) == "203.0.113.5"
    assert rate_limit.client_ip(FakeRequest("10.0.0.1"), {"TRUST_PROXY": flag}) == "10.0.0.1"


def test_client_ip_without_client():
    assert rate_limit.client_ip(FakeRequest(None), {}) == "unknown"


def test_email_limit_settings_from_env_and_defaults():
    from src.services.rate_limit import EmailLimitSettings, email_limit_settings_from_env

    assert email_limit_settings_from_env({}) == EmailLimitSettings(3, 20, 900, 60, 5)
    s = email_limit_settings_from_env({"PASSWORD_RESET_MAX_PER_EMAIL": "2", "VERIFY_RESEND_MAX_PER_HOUR": "x"})
    assert (s.reset_per_email, s.resend_per_hour) == (2, 5)


def test_email_limiter_counts_requests_not_failures():
    from src.services.rate_limit import EmailLimitSettings, EmailRequestLimiter, too_many_requests_message

    now = [0.0]
    lim = EmailRequestLimiter(EmailLimitSettings(reset_per_email=2), clock=lambda: now[0])
    assert lim.take_reset_email("a@b.co") == 0 and lim.take_reset_email("a@b.co") == 0
    assert lim.take_reset_email("a@b.co") > 0
    assert lim.take_resend(1) == 0 and lim.take_resend(1) == 60
    now[0] = 60
    assert lim.take_resend(1) == 0
    assert too_many_requests_message(12.2).endswith("13 giây.") and too_many_requests_message(61).endswith("2 phút.")
