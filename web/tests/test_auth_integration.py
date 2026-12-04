"""Recette HTTP du lot auth/MFA, sans identité Flask-Login simulée."""
import logging
import re
from datetime import timedelta, timezone
from urllib.parse import urlsplit

import pyotp
import pytest
from cryptography.fernet import Fernet

from app import create_app
from app.extensions import db
from app.models import AuthSession, User
from app.modules.mfa import services as mfa_services
from app.security import auth_sessions as sessions
from app.security.encryption import decrypt_secret
from app.security.passwords import verify_password

ORIGIN = "https://localhost"
REGISTER = "/auth/register"
LOGIN = "/auth/login"
SETUP = "/mfa/setup"
VERIFY = "/mfa/verify"
PROFILE = "/auth/profile"
LOGOUT = "/auth/logout"
EMAIL = "integration@example.com"
PASSWORD = "SyntheticIntegrationPassword123!"
USERNAME = "integration_user"


@pytest.fixture
def audit_app(tmp_path):
    # Factory réelle, base isolée sur disque et clés exclusivement synthétiques.
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "synthetic-integration-signing-key",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'audit.sqlite3').as_posix()}",
        "SESSION_COOKIE_SECURE": True,
        "RATELIMIT_STORAGE_URI": "memory://",
        "SESSION_PROTECTION": "strong",
    })
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def clock(monkeypatch):
    # Ne pas dépendre du passage réel à la période TOTP suivante.
    now = sessions.utc_now()
    value = [now.replace(second=(now.second // 30) * 30 + 5, microsecond=0)]
    monkeypatch.setattr(sessions, "utc_now", lambda: value[0])
    monkeypatch.setattr(mfa_services, "utc_now", lambda: value[0])
    return value


def get(client, path):
    return client.get(path, base_url=ORIGIN)


def csrf(client, path):
    page = get(client, path)
    assert page.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.get_data(as_text=True))
    assert match is not None
    return match.group(1)


def post(client, path, data, *, referer=None):
    # Flask-WTF vérifie également le Referer lors d'une requête HTTPS.
    return client.post(path, base_url=ORIGIN, data=data,
                       headers={"Referer": ORIGIN + (referer or path)})


def register(client):
    response = post(client, REGISTER, {
        "username": USERNAME, "email": EMAIL,
        "password": PASSWORD, "confirm_password": PASSWORD,
        "role": "ADMIN", "mfa_enabled": "true", "is_active": "false",
        "csrf_token": csrf(client, REGISTER),
    })
    assert (response.status_code, response.location) == (303, LOGIN)
    return response


def login(client, password=PASSWORD):
    return post(client, LOGIN, {"email": EMAIL, "password": password,
                                "csrf_token": csrf(client, LOGIN)})


def cookie_value(app, client):
    cookie = client.get_cookie(app.config["SESSION_COOKIE_NAME"])
    assert cookie is not None
    return cookie.value


def cookie_data(app, client):
    # Le cookie signé n'est pas chiffré : examiner ses données dans le test.
    serializer = app.session_interface.get_signing_serializer(app)
    return serializer.loads(cookie_value(app, client))


def assert_private_denied(client, *, pending=False):
    response = get(client, PROFILE)
    assert response.status_code == (401 if pending else 302)
    if pending:
        assert "Location" not in response.headers
    else:
        assert response.headers["Location"] == LOGIN
    assert response.headers["Cache-Control"] == "no-store"


def code_at(secret, clock):
    timestamp = int(clock[0].replace(tzinfo=timezone.utc).timestamp())
    return pyotp.TOTP(secret).at(timestamp)


def enroll(app, client, clock):
    register(client)
    assert_private_denied(client)
    assert login(client).location == SETUP
    assert_private_denied(client, pending=True)
    for path in ("/evaluation/", "/admin/"):
        denied = get(client, path)
        assert denied.status_code == 401
        assert "Location" not in denied.headers
    pending = cookie_data(app, client)[sessions.TOKEN_KEY]
    response = post(client, SETUP, {"action": "generate", "csrf_token": csrf(client, SETUP)})
    assert (response.status_code, response.location) == (303, SETUP)
    with app.app_context():
        account = User.query.filter_by(email=EMAIL).one()
        assert account.role == "USER" and account.is_active
        assert not account.mfa_enabled and account.mfa_last_used_step is None
        secret = decrypt_secret(account.mfa_secret_encrypted)
        assert account.mfa_secret_encrypted != secret
        assert account.password_hash.startswith("$argon2id$")
        assert verify_password(account.password_hash, PASSWORD)
    page = get(client, SETUP)
    assert secret in page.get_data(as_text=True)
    assert "data:image/png;base64," in page.get_data(as_text=True)
    assert page.headers["Cache-Control"] == "no-store"
    code = code_at(secret, clock)
    response = post(client, SETUP, {"action": "activate", "code": code,
                                    "csrf_token": csrf(client, SETUP)})
    assert (response.status_code, response.location) == (303, "/")
    data = cookie_data(app, client)
    assert not any(key in data for key in sessions.PENDING_KEYS)
    assert data[sessions.FULL_TOKEN_KEY] != pending
    assert PASSWORD not in repr(data) and secret not in repr(data)
    return secret, pending, response


def logout(client):
    response = post(client, LOGOUT, {"csrf_token": csrf(client, PROFILE)}, referer=PROFILE)
    assert (response.status_code, response.location) == (303, LOGIN)
    return response


def test_full_public_journey_and_relogin(audit_app, clock):
    app = audit_app
    client = app.test_client()
    secret, pending, _ = enroll(app, client, clock)
    first_token = cookie_data(app, client)[sessions.FULL_TOKEN_KEY]
    profile = get(client, PROFILE)
    assert profile.status_code == 200
    html = profile.get_data(as_text=True)
    assert EMAIL in html and USERNAME in html and "MFA activé" in html
    assert PASSWORD not in html and secret not in html and first_token not in html
    old_code = code_at(secret, clock)
    logout(client)
    assert_private_denied(client)
    assert login(client).location == VERIFY
    assert_private_denied(client, pending=True)
    response = post(client, VERIFY, {"code": old_code, "csrf_token": csrf(client, VERIFY)})
    assert response.status_code == 401
    assert_private_denied(client, pending=True)
    clock[0] += timedelta(seconds=30)
    response = post(client, VERIFY, {"code": code_at(secret, clock),
                                     "csrf_token": csrf(client, VERIFY)})
    assert (response.status_code, response.location) == (303, "/")
    assert get(client, PROFILE).status_code == 200
    second_token = cookie_data(app, client)[sessions.FULL_TOKEN_KEY]
    assert second_token != first_token
    logout(client)
    assert_private_denied(client)
    with app.app_context():
        account = User.query.one()
        assert account.role == "USER" and account.mfa_enabled
        assert decrypt_secret(account.mfa_secret_encrypted) == secret
        rows = AuthSession.query.filter_by(user_id=account.id).all()
        assert len(rows) == 4
        assert all(row.revoked_at is not None for row in rows)
        hashes = {row.token_hash for row in rows}
        for raw in (pending, first_token, second_token):
            assert sessions.hash_session_token(raw) in hashes and raw not in hashes


def test_tampered_signed_cookie_cannot_open_profile(audit_app, clock):
    app = audit_app
    original = app.test_client()
    enroll(app, original, clock)
    name = app.config["SESSION_COOKIE_NAME"]
    payload, signature = cookie_value(app, original).rsplit(".", 1)
    # Modifier le premier caractère de la signature (pas un bit de padding).
    forged = payload + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
    other = app.test_client()
    other.set_cookie(name, forged, secure=True)
    assert_private_denied(other)
    assert get(original, PROFILE).status_code == 200


def test_csrf_from_other_browser_cannot_logout(audit_app, clock):
    app = audit_app
    client = app.test_client()
    enroll(app, client, clock)
    csrf(client, PROFILE)
    other = app.test_client()
    foreign_token = csrf(other, LOGIN)
    response = post(client, LOGOUT, {"csrf_token": foreign_token}, referer=PROFILE)
    assert response.status_code == 400
    assert get(client, PROFILE).status_code == 200
    logout(client)
    assert_private_denied(client)


def test_https_authenticated_cookie_and_headers(audit_app, clock):
    client = audit_app.test_client()
    _, _, response = enroll(audit_app, client, clock)
    name = audit_app.config["SESSION_COOKIE_NAME"]
    headers = [item for item in response.headers.getlist("Set-Cookie") if item.startswith(name + "=")]
    assert headers
    cookie = headers[-1].lower()
    assert "; secure" in cookie and "; httponly" in cookie and "; samesite=lax" in cookie
    assert "; expires=" in cookie
    profile = get(client, PROFILE)
    assert profile.status_code == 200
    assert profile.headers["Strict-Transport-Security"] == "max-age=31536000"
    assert profile.headers["Cache-Control"] == "no-store"
    assert profile.headers["X-Frame-Options"] == "DENY"
    assert profile.headers["X-Content-Type-Options"] == "nosniff"
    assert profile.headers["Referrer-Policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in profile.headers["Content-Security-Policy"]
    assert "form-action 'self'" in profile.headers["Content-Security-Policy"]


@pytest.mark.parametrize("path", [REGISTER, LOGIN])
def test_oversized_form_rejected_without_database_changes(audit_app, path):
    client = audit_app.test_client()
    response = post(client, path, {"csrf_token": csrf(client, path),
                                   "password": "x" * (audit_app.config["MAX_CONTENT_LENGTH"] + 1024)})
    assert response.status_code == 413
    assert response.headers["Cache-Control"] == "no-store"
    with audit_app.app_context():
        assert User.query.count() == 0
        assert AuthSession.query.count() == 0


def test_revocation_survives_new_application_instance(audit_app, clock):
    app = audit_app
    client = app.test_client()
    enroll(app, client, clock)
    csrf(client, PROFILE)
    name = app.config["SESSION_COOKIE_NAME"]
    old_cookie = cookie_value(app, client)
    config = {key: app.config[key] for key in (
        "TESTING", "SECRET_KEY", "MFA_ENCRYPTION_KEY", "SQLALCHEMY_DATABASE_URI",
        "SESSION_COOKIE_SECURE", "RATELIMIT_STORAGE_URI", "SESSION_PROTECTION",
    )}
    logout(client)
    with app.app_context():
        db.session.remove()
        db.engine.dispose()
    # Nouvelle factory, mêmes clés et même base : aucune recréation de tables.
    restarted = create_app(config)
    try:
        replay = restarted.test_client()
        replay.set_cookie(name, old_cookie, secure=True)
        assert_private_denied(replay)
        with restarted.app_context():
            assert User.query.count() == 1
            assert AuthSession.query.filter_by(state="AUTHENTICATED").one().revoked_at is not None
    finally:
        with restarted.app_context():
            db.session.remove()
            db.engine.dispose()


def test_failed_authentication_does_not_reflect_credentials(audit_app, caplog):
    client = audit_app.test_client()
    wrong = "SyntheticWrongCredential987!"
    caplog.set_level(logging.INFO)
    register(client)
    response = login(client, wrong)
    assert response.status_code == 401
    assert wrong not in response.get_data(as_text=True)
    assert PASSWORD not in response.get_data(as_text=True)
    assert wrong not in caplog.text and PASSWORD not in caplog.text
    assert_private_denied(client)
    with audit_app.app_context():
        assert User.query.count() == 1
        assert AuthSession.query.count() == 0


def test_https_foreign_referer_rejected_even_with_valid_csrf(audit_app):
    client = audit_app.test_client()
    token = csrf(client, REGISTER)
    response = client.post(REGISTER, base_url=ORIGIN, data={
        "username": USERNAME, "email": EMAIL, "password": PASSWORD,
        "confirm_password": PASSWORD, "csrf_token": token,
    }, headers={"Referer": "https://foreign.example/"})
    assert response.status_code == 400
    with audit_app.app_context():
        assert User.query.count() == 0
        assert AuthSession.query.count() == 0