from app import create_app
from app.security_utils import LoginRateLimiter, mask_ip


def test_session_cookie_security_flags():
    app = create_app()
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert isinstance(app.config["SESSION_COOKIE_SECURE"], bool)


def test_login_rate_limiter_and_ip_masking():
    limiter = LoginRateLimiter(max_attempts=3, window_seconds=60)
    key = "127.0.0.1:abc123"

    assert limiter.is_limited(key) is False
    assert limiter.record_failure(key) == 1
    assert limiter.record_failure(key) == 2
    assert limiter.is_limited(key) is False
    assert limiter.record_failure(key) == 3
    assert limiter.is_limited(key) is True

    limiter.reset(key)
    assert limiter.is_limited(key) is False
    assert mask_ip("192.168.1.45") == "192.168.1.x"


def test_post_request_without_csrf_token_is_rejected(tmp_path):
    db_path = tmp_path / "csrf_check.sqlite"
    app = create_app()
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
    )
    client = app.test_client()

    # Invia un POST senza token CSRF (es. su /auth/logout o /auth/login)
    response = client.post("/auth/logout", follow_redirects=False)
    assert response.status_code == 400