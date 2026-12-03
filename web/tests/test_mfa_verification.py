"""Vérification TOTP par le vrai parcours HTTP, sans identité simulée."""
import re
from datetime import timedelta, timezone
from html import unescape

import pyotp
import pytest
from flask_login import login_required
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import AuthSession, Role, User
from app.modules.auth.services import register_user
from app.modules.mfa import services
from app.security import auth_sessions
from app.security.encryption import decrypt_secret

LOGIN = "/auth/login"
VERIFY = "/mfa/verify"
SETUP = "/mfa/setup"
PASSWORD = "SyntheticTestPassword123!"


def csrf(client, path):
    page = client.get(path)
    assert page.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^\"]+)"', page.get_data(as_text=True))
    assert match
    return match.group(1)


def login(client, email):
    return client.post(LOGIN, data={"email": email, "password": PASSWORD,
                                    "csrf_token": csrf(client, LOGIN)})


def submit(client, code, token, ip="127.0.0.1", **extra):
    return client.post(VERIFY, data=dict(code=code, csrf_token=token, **extra),
                       environ_overrides={"REMOTE_ADDR": ip})


def step_at(now):
    return int(now.replace(tzinfo=timezone.utc).timestamp()) // 30


@pytest.fixture
def clock(app, monkeypatch):
    clock = [auth_sessions.utc_now()]
    monkeypatch.setattr(auth_sessions, "utc_now", lambda: clock[0])
    monkeypatch.setattr(services, "utc_now", lambda: clock[0])
    app.config["SESSION_PROTECTION"] = "strong"

    @app.get("/__test__/verify-private")
    @login_required
    def private():
        return "PRIVATE"

    return clock


@pytest.fixture
def enrolled(app, client, make_user, clock):
    user = make_user("verify_user")
    with app.app_context():
        secret = decrypt_secret(db.session.get(User, user.id).mfa_secret_encrypted)
        db.session.get(User, user.id).mfa_last_used_step = step_at(clock[0]) - 1
        db.session.commit()
    assert login(client, user.email).location == VERIFY
    return user.id, user.email, secret


def current_code(enrolled, clock):
    return pyotp.TOTP(enrolled[2]).at(step_at(clock[0]) * 30)


def wrong_code(code):
    return f"{(int(code) + 1) % 1000000:06d}"


def assert_denied(app, client, enrolled, clock):
    assert client.get("/__test__/identity").json["authenticated"] is False
    with app.app_context():
        assert AuthSession.query.filter_by(state="AUTHENTICATED").count() == 0
        user = db.session.get(User, enrolled[0])
        assert user.mfa_enabled
        assert user.mfa_last_used_step == step_at(clock[0]) - 1


def test_verify_get_never_exposes_secret(app, client, enrolled, clock):
    response = client.get(VERIFY)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert b'name="code"' in response.data
    assert b'autocomplete="one-time-code"' in response.data
    assert enrolled[2] not in response.get_data(as_text=True)
    assert b'data:image/png;base64,' not in response.data
    assert_denied(app, client, enrolled, clock)
    with app.app_context():
        assert AuthSession.query.one().revoked_at is None


def test_verify_success(app, client, enrolled, clock):
    uid, _, secret = enrolled
    assert client.get("/__test__/verify-private").status_code == 302
    token = csrf(client, VERIFY)
    with client.session_transaction() as cookie:
        old_token = cookie[auth_sessions.TOKEN_KEY]
    with app.app_context():
        encrypted = db.session.get(User, uid).mfa_secret_encrypted
    response = submit(client, current_code(enrolled, clock), token, role="ADMIN", next="https://example.com/")
    assert response.status_code == 303 and response.location == "/"
    with client.session_transaction() as cookie:
        new_token = cookie[auth_sessions.FULL_TOKEN_KEY]
        assert new_token != old_token and cookie.permanent
        assert cookie["_user_id"] == str(uid)
        assert not any(k in cookie for k in auth_sessions.PENDING_KEYS)
        assert secret not in str(dict(cookie))
    with app.app_context():
        user = db.session.get(User, uid)
        assert user.mfa_enabled and user.mfa_last_used_step == step_at(clock[0])
        assert user.mfa_secret_encrypted == encrypted and user.role == "USER"
        old = AuthSession.query.filter_by(token_hash=auth_sessions.hash_session_token(old_token)).one()
        assert old.revoked_at is not None
        full = AuthSession.query.filter_by(state="AUTHENTICATED").one()
        assert full.token_hash == auth_sessions.hash_session_token(new_token)
        assert full.expires_at - full.created_at == timedelta(minutes=30)
    assert client.get("/__test__/identity").json == {"authenticated": True, "role": "USER"}
    assert client.get("/__test__/verify-private").status_code == 200
    assert client.get(VERIFY).status_code == 403
    assert client.get(SETUP).status_code == 403


@pytest.mark.parametrize("code", ["", "12345", "1234567", "abcdef", "１２３４５６"])
def test_verify_bad_format(app, client, enrolled, clock, code):
    assert submit(client, code, csrf(client, VERIFY)).status_code == 400
    assert_denied(app, client, enrolled, clock)


def test_verify_wrong_code(app, client, enrolled, clock):
    code = wrong_code(current_code(enrolled, clock))
    response = submit(client, code, csrf(client, VERIFY))
    assert response.status_code == 401
    assert "Code incorrect, expiré ou déjà utilisé" in unescape(response.get_data(as_text=True))
    assert f'value="{code}"' not in response.get_data(as_text=True)
    assert enrolled[2] not in response.get_data(as_text=True)
    assert_denied(app, client, enrolled, clock)


@pytest.mark.parametrize("offset", [-1, 1])
def test_verify_noncurrent_step(app, client, enrolled, clock, offset):
    code = pyotp.TOTP(enrolled[2]).at((step_at(clock[0]) + offset) * 30)
    if code == current_code(enrolled, clock):
        code = wrong_code(code)  # collision numérique possible entre deux pas
    assert submit(client, code, csrf(client, VERIFY)).status_code == 401
    assert_denied(app, client, enrolled, clock)


def test_verify_csrf(app, client, enrolled, clock):
    assert submit(client, current_code(enrolled, clock), "invalid").status_code == 400
    assert_denied(app, client, enrolled, clock)


@pytest.mark.parametrize("reason", ["expired", "revoked", "disabled"])
def test_verify_invalid_pending(app, client, enrolled, clock, reason):
    token = csrf(client, VERIFY)
    with app.app_context():
        row = AuthSession.query.one()
        if reason == "expired":
            row.created_at = clock[0] - timedelta(minutes=6)
            row.expires_at = clock[0] - timedelta(minutes=1)
        elif reason == "revoked":
            row.revoked_at = clock[0]
        else:
            db.session.get(User, enrolled[0]).is_active = False
        db.session.commit()
    response = submit(client, current_code(enrolled, clock), token)
    assert response.status_code == 303 and response.location == LOGIN
    assert_denied(app, client, enrolled, clock)


def test_verify_anonymous_and_unenrolled(app, client):
    assert client.get(VERIFY).location == LOGIN
    with app.app_context():
        register_user("verify_new", "new@example.com", PASSWORD)
    assert login(client, "new@example.com").location == SETUP
    assert client.get(VERIFY).location == SETUP
    assert submit(client, "123456", csrf(client, SETUP)).location == SETUP
    with app.app_context():
        assert AuthSession.query.filter_by(state="AUTHENTICATED").count() == 0


def test_verify_rejects_same_step_across_clients(app, client, enrolled, clock):
    other = app.test_client()
    assert login(other, enrolled[1]).location == VERIFY
    code = current_code(enrolled, clock)
    assert submit(client, code, csrf(client, VERIFY)).status_code == 303
    assert submit(other, code, csrf(other, VERIFY)).status_code == 401
    assert other.get("/__test__/identity").json["authenticated"] is False
    with app.app_context():
        assert AuthSession.query.filter_by(state="AUTHENTICATED").count() == 1
        assert AuthSession.query.filter_by(state="PENDING", revoked_at=None).count() == 1
    clock[0] += timedelta(seconds=30)
    assert submit(other, current_code(enrolled, clock), csrf(other, VERIFY)).status_code == 303
    assert other.get("/__test__/identity").json["authenticated"] is True


def test_verify_replay_old_cookie(app, client, enrolled, clock):
    token = csrf(client, VERIFY)
    name = app.config["SESSION_COOKIE_NAME"]
    old_cookie = client.get_cookie(name).value
    code = current_code(enrolled, clock)
    assert submit(client, code, token).status_code == 303
    replay = app.test_client()
    replay.set_cookie(name, old_cookie)
    assert submit(replay, code, token).location == LOGIN
    assert replay.get("/__test__/identity").json["authenticated"] is False
    with app.app_context():
        assert AuthSession.query.filter_by(state="AUTHENTICATED").count() == 1


def test_verify_rollback(app, client, enrolled, clock, monkeypatch):
    def fail(*args, **kwargs):
        raise SQLAlchemyError("synthetic failure")
    monkeypatch.setattr(services, "stage_authenticated_session", fail)
    assert submit(client, current_code(enrolled, clock), csrf(client, VERIFY)).status_code == 500
    assert_denied(app, client, enrolled, clock)
    with app.app_context():
        assert AuthSession.query.one().revoked_at is None


def test_verify_corrupt_secret(app, client, enrolled, clock):
    with app.app_context():
        db.session.get(User, enrolled[0]).mfa_secret_encrypted = "invalid-encrypted-value"
        db.session.commit()
    assert submit(client, current_code(enrolled, clock), csrf(client, VERIFY)).status_code == 500
    assert_denied(app, client, enrolled, clock)
    with app.app_context():
        assert db.session.get(User, enrolled[0]).mfa_secret_encrypted == "invalid-encrypted-value"


def test_verify_ip_limit(app, client, enrolled, clock):
    token = csrf(client, VERIFY)
    for _ in range(5):
        assert submit(client, wrong_code(current_code(enrolled, clock)), token).status_code == 401
    assert submit(client, current_code(enrolled, clock), token).status_code == 429
    assert_denied(app, client, enrolled, clock)


def test_verify_account_limit_across_ips(app, client, enrolled, clock):
    token = csrf(client, VERIFY)
    for i in range(10):
        assert submit(client, wrong_code(current_code(enrolled, clock)), token, f"192.0.2.{i+1}").status_code == 401
    assert submit(client, current_code(enrolled, clock), token, "192.0.2.100").status_code == 429
    assert_denied(app, client, enrolled, clock)


def test_verify_admin_role(app, client, make_user, clock):
    admin = make_user("verify_admin", Role.ADMIN)
    with app.app_context():
        secret = decrypt_secret(db.session.get(User, admin.id).mfa_secret_encrypted)
    assert login(client, admin.email).location == VERIFY
    code = pyotp.TOTP(secret).at(step_at(clock[0]) * 30)
    assert submit(client, code, csrf(client, VERIFY)).status_code == 303
    assert client.get("/__test__/identity").json == {"authenticated": True, "role": "ADMIN"}


def test_verify_after_real_activation(app, client, clock):
    email = "fresh@example.com"
    with app.app_context():
        uid = register_user("fresh_verify", email, PASSWORD).id
    assert login(client, email).location == SETUP
    assert client.post(SETUP, data={"csrf_token": csrf(client, SETUP)}).status_code == 303
    with app.app_context():
        secret = decrypt_secret(db.session.get(User, uid).mfa_secret_encrypted)
    code = pyotp.TOTP(secret).at(step_at(clock[0]) * 30)
    assert client.post(SETUP, data={"action": "activate", "code": code,
                                   "csrf_token": csrf(client, SETUP)}).status_code == 303
    other = app.test_client()
    assert login(other, email).location == VERIFY
    assert submit(other, code, csrf(other, VERIFY)).status_code == 401
    clock[0] += timedelta(seconds=30)
    next_code = pyotp.TOTP(secret).at(step_at(clock[0]) * 30)
    assert submit(other, next_code, csrf(other, VERIFY)).status_code == 303
    assert other.get("/__test__/identity").json["authenticated"] is True
