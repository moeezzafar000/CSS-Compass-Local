from app.services import passwords
from app.services.rate_limit import SlidingWindowLimiter


def test_password_hash_is_argon2id_and_verifies() -> None:
    hashed = passwords.hash_password("a-long-password")
    assert hashed.startswith("$argon2id$")
    assert passwords.verify_password("a-long-password", hashed) == (True, None)
    assert passwords.verify_password("another-password", hashed)[0] is False


def test_limiter_window_slides() -> None:
    now = [0.0]
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    assert limiter.acquire("k") is None
    now[0] = 30
    assert limiter.acquire("k") is None
    assert limiter.acquire("k") == 30
    now[0] = 60
    assert limiter.acquire("k") is None
    limiter.reset("k")
    assert limiter.acquire("k") is None
