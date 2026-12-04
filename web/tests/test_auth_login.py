import re
from datetime import timedelta
from html import unescape

import pytest
from argon2 import PasswordHasher
from flask_login import login_required
from sqlalchemy import select

from app.extensions import db
from app.models import AuthSession, SessionState, User
from app.modules.auth.login_service import DUMMY_HASH
from app.modules.auth.services import register_user
from app.security.auth_sessions import (
    TOKEN_KEY, generate_session_token, hash_session_token,
    revoke_user_sessions, utc_now,
)
from app.security.passwords import verify_password, needs_rehash

URL = "/auth/login"
PASSWORD = "SyntheticTestPassword123!"
FAILURE = "Identifiants incorrects ou connexion impossible."


def csrf_data(client, email, password=PASSWORD, **overrides):
    response = client.get(URL)
    assert response.status_code == 200
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', response.get_data(as_text=True))
    assert token is not None
    data = dict(email=email, password=password, csrf_token=token.group(1))
    data.update(overrides)
    return data


def post_login(client, email, password=PASSWORD, ip="127.0.0.1", **overrides):
    return client.post(URL, data=csrf_data(client, email, password, **overrides),
                       environ_overrides={"REMOTE_ADDR": ip})


def test_token_generation():
    tokens = {generate_session_token() for _ in range(100)}
    assert len(tokens) == 100
    assert all(len(t) == 43 and len(hash_session_token(t)) == 64 for t in tokens)
    assert all(hash_session_token(t) is None for t in (None, "bad", "é" * 43, "x" * 44))


def test_login_page(client):
    response = client.get(URL)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert b'name="email"' in response.data
    assert b'autocomplete="current-password"' in response.data
    assert b'data-password-toggle' in response.data


@pytest.mark.parametrize("enrolled", [False, True])
def test_valid_login_only_creates_pending_session(app, client, make_user, enrolled):
    if enrolled:
        account = make_user("login_user")
        account_id = account.id
    else:
        with app.app_context():
            account_id = register_user("login_user", "login_user@example.com", PASSWORD).id
    @app.get("/__test__/private-login")
    @login_required
    def private_login():
        return "PRIVATE"
    response = post_login(client, " LOGIN_USER@EXAMPLE.COM ", role="ADMIN", mfa_enabled="true")
    assert response.status_code == 303
    assert response.location == ("/mfa/verify" if enrolled else "/mfa/setup")
    with client.session_transaction() as cookie:
        assert cookie["pending_user_id"] == account_id
        assert type(cookie["pending_auth_at"]) is int
        token = cookie[TOKEN_KEY]
        assert "_user_id" not in cookie and PASSWORD not in str(dict(cookie))
    with app.app_context():
        row = db.session.scalar(select(AuthSession))
        assert row.token_hash == hash_session_token(token)
        assert row.token_hash != token
        assert row.user_id == account_id
        assert row.state == SessionState.PENDING.value
        assert row.expires_at - row.created_at == timedelta(minutes=5)
        assert row.revoked_at is None
        assert row.user.role == "USER"
    assert client.get("/__test__/identity").json["authenticated"] is False
    private = client.get("/__test__/private-login")
    assert private.status_code == 302 and private.location.startswith(URL)
    assert client.get(response.location).status_code == 200
    assert client.post(response.location, data={}).status_code in (400, 405)


@pytest.mark.parametrize("case", ["unknown", "wrong", "disabled"])
def test_login_failure_generic(app, client, make_user, case):
    make_user("login_user", active=case != "disabled")
    response = post_login(client, "unknown@example.com" if case == "unknown" else "login_user@example.com",
                          "WrongSyntheticPassword!" if case == "wrong" else PASSWORD)
    assert response.status_code == 401
    assert FAILURE in unescape(response.get_data(as_text=True))
    assert PASSWORD not in response.get_data(as_text=True)
    with app.app_context():
        assert AuthSession.query.count() == 0
    with client.session_transaction() as cookie:
        assert TOKEN_KEY not in cookie and "_user_id" not in cookie


def test_unknown_email_uses_dummy_hash(client, monkeypatch):
    calls = []
    def fake_verify(encoded, password):
        calls.append(encoded)
        return True  # même un succès du hash fictif ne doit jamais authentifier
    monkeypatch.setattr("app.modules.auth.login_service.verify_password", fake_verify)
    assert post_login(client, "unknown@example.com").status_code == 401
    assert calls == [DUMMY_HASH]


def test_login_requires_csrf(app, client, user):
    response = client.post(URL, data={"email": user.email, "password": PASSWORD})
    assert response.status_code == 400
    with app.app_context():
        assert AuthSession.query.count() == 0


def test_login_ignores_external_next(client, user):
    data = csrf_data(client, user.email, next="https://example.com/")
    response = client.post(URL + "?next=https://example.com/", data=data)
    assert response.status_code == 303 and response.location == "/mfa/verify"


def test_login_rehashes_old_password(app, client, user):
    old = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(PASSWORD)
    with app.app_context():
        db.session.get(User, user.id).password_hash = old
        db.session.commit()
    assert post_login(client, user.email).status_code == 303
    with app.app_context():
        new = db.session.get(User, user.id).password_hash
        assert new != old and not needs_rehash(new)
        assert verify_password(new, PASSWORD)


def test_login_rotates_pending_session_and_revokes_old_cookie(app, client, user):
    assert post_login(client, user.email).status_code == 303
    old_cookie = client.get_cookie(app.config["SESSION_COOKIE_NAME"]).value
    with client.session_transaction() as cookie:
        old_token = cookie[TOKEN_KEY]
    assert post_login(client, user.email).status_code == 303
    with client.session_transaction() as cookie:
        assert cookie[TOKEN_KEY] != old_token
    with app.app_context():
        old = AuthSession.query.filter_by(token_hash=hash_session_token(old_token)).one()
        assert old.revoked_at is not None
        assert AuthSession.query.count() == 2
    replay = app.test_client()
    replay.set_cookie(app.config["SESSION_COOKIE_NAME"], old_cookie)
    assert replay.get("/mfa/verify").location == URL


@pytest.mark.parametrize("state", ["expired", "revoked", "disabled"])
def test_invalid_pending_session_is_rejected(app, client, user, state):
    assert post_login(client, user.email).status_code == 303
    with app.app_context():
        row = db.session.scalar(select(AuthSession))
        if state == "expired":
            row.created_at = utc_now() - timedelta(minutes=6)
            row.expires_at = row.created_at + timedelta(minutes=5)
        elif state == "revoked":
            row.revoked_at = utc_now()
        else:
            db.session.get(User, user.id).is_active = False
        db.session.commit()
    response = client.get("/mfa/verify")
    assert response.status_code == 303 and response.location == URL
    with client.session_transaction() as cookie:
        assert TOKEN_KEY not in cookie and "pending_user_id" not in cookie


def test_pending_cookie_without_server_token_denied(client, user):
    with client.session_transaction() as cookie:
        cookie["pending_user_id"] = user.id
        cookie["pending_auth_at"] = 1
    response = client.get("/mfa/verify")
    assert response.status_code == 303 and response.location == URL


def test_revocation_survives_reactivation(app, client, user):
    assert post_login(client, user.email).status_code == 303
    with app.app_context():
        account = db.session.get(User, user.id)
        account.is_active = False
        assert revoke_user_sessions(user.id) == 1
        db.session.commit()
        account.is_active = True
        db.session.commit()
    assert client.get("/mfa/verify").location == URL


def test_login_ip_limit(client):
    for i in range(5):
        assert post_login(client, f"unknown{i}@example.com").status_code == 401
    assert post_login(client, "other@example.com").status_code == 429


def test_login_identifier_limit_across_ips(client):
    for i in range(10):
        assert post_login(client, " Unknown@EXAMPLE.COM ", ip=f"192.0.2.{i+1}").status_code == 401
    assert post_login(client, "unknown@example.com", ip="192.0.2.50").status_code == 429


def test_direct_mfa_access_without_login(client):
    for path in ("/mfa/setup", "/mfa/verify"):
        response = client.get(path)
        assert response.status_code == 303 and response.location == URL
