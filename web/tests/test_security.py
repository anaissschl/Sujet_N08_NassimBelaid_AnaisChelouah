import pytest

from cryptography.fernet import Fernet, InvalidToken

from app import create_app
from app.extensions import limiter

from app.security.passwords import (
    hash_password,
    verify_password
)

from app.security.encryption import (
    encrypt_secret,
    decrypt_secret
)


@pytest.fixture
def app():

    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-secret",
        "MFA_ENCRYPTION_KEY": (
            Fernet.generate_key().decode()
        ),
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SESSION_COOKIE_SECURE": False,
        "RATELIMIT_STORAGE_URI": "memory://"
    })

    @application.get("/test-limiter")
    @limiter.limit("2 per minute")
    def test_limiter_route():
        return "OK"

    @application.post("/test-csrf")
    def test_csrf_route():
        return "OK"

    return application


def test_password_hashing():

    password = "SyntheticPassword123!"

    hashed = hash_password(password)

    assert hashed != password
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, password)


def test_wrong_password():

    hashed = hash_password("SyntheticPassword123!")

    assert not verify_password(
        hashed,
        "IncorrectPassword"
    )


def test_unique_password_hashes():

    password = "SyntheticPassword123!"

    assert hash_password(password) != hash_password(password)


def test_mfa_encryption(app):

    with app.app_context():

        secret = "SYNTHETIC_TEST_SECRET"

        encrypted = encrypt_secret(secret)

        assert encrypted != secret
        assert decrypt_secret(encrypted) == secret


def test_invalid_encrypted_secret(app):

    with app.app_context():

        with pytest.raises(InvalidToken):
            decrypt_secret("invalid-token")


def test_security_headers(app):

    client = app.test_client()

    response = client.get("/")

    assert response.status_code == 200

    assert response.headers["X-Frame-Options"] == "DENY"

    assert response.headers[
        "X-Content-Type-Options"
    ] == "nosniff"

    assert response.headers["Cache-Control"] == "no-store"

    assert "Content-Security-Policy" in response.headers


def test_csrf_protection(app):

    client = app.test_client()

    response = client.post("/test-csrf")

    assert response.status_code == 400


def test_rate_limiting(app):

    client = app.test_client()

    assert client.get("/test-limiter").status_code == 200
    assert client.get("/test-limiter").status_code == 200
    assert client.get("/test-limiter").status_code == 429


def test_error_handling(app):

    client = app.test_client()

    response = client.get("/nonexistent-page")

    assert response.status_code == 404
    assert b"Page introuvable" in response.data
    assert response.headers["Cache-Control"] == "no-store"