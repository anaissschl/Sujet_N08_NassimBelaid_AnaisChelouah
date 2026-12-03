"""Cycle de vie des sessions via les vrais parcours HTTP, sans bypass MFA."""
import re
from datetime import timedelta, timezone

import pyotp
import pytest
from flask import session
from flask_login import login_required

from app.extensions import db
from app.models import AuthSession, User
from app.modules.mfa import services
from app.security import auth_sessions as sessions
from app.security.encryption import decrypt_secret

LOGIN = "/auth/login"
VERIFY = "/mfa/verify"
PRIVATE = "/__test__/session-private"
PASSWORD = "SyntheticTestPassword123!"


@pytest.fixture
def clock(app, monkeypatch):
    now = [sessions.utc_now().replace(microsecond=0)]
    monkeypatch.setattr(sessions, "utc_now", lambda: now[0])
    monkeypatch.setattr(services, "utc_now", lambda: now[0])
    app.config["SESSION_PROTECTION"] = "strong"

    @app.get(PRIVATE)
    @login_required
    def private():
        return "PRIVATE"

    return now


def csrf(client, path):
    response = client.get(path)
    assert response.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^\"]+)"', response.get_data(as_text=True))
    assert match
    return match.group(1)


def pending(app, account):
    client = app.test_client()
    response = client.post(LOGIN, data={"email": account.email, "password": PASSWORD,
                                        "csrf_token": csrf(client, LOGIN)})
    assert (response.status_code, response.location) == (303, VERIFY)
    return client


def complete(app, account, clock):
    client = pending(app, account)
    with app.app_context():
        secret = decrypt_secret(db.session.get(User, account.id).mfa_secret_encrypted)
    timestamp = int(clock[0].replace(tzinfo=timezone.utc).timestamp())
    code = pyotp.TOTP(secret).at(timestamp)
    response = client.post(VERIFY, data={"code": code, "csrf_token": csrf(client, VERIFY)})
    assert (response.status_code, response.location) == (303, "/")
    return client


def token(client, key):
    with client.session_transaction() as cookie:
        return cookie[key]


def row_for(value):
    return AuthSession.query.filter_by(token_hash=sessions.hash_session_token(value)).one()


def test_absolute_full_expiry(app, user, clock):
    client = complete(app, user, clock)
    value = token(client, sessions.FULL_TOKEN_KEY)
    clock[0] += timedelta(minutes=29, seconds=59)
    assert client.get(PRIVATE).status_code == 200
    with app.app_context():
        row = row_for(value)
        assert row.expires_at - row.created_at == timedelta(minutes=30)
    clock[0] += timedelta(seconds=1)
    assert client.get(PRIVATE).status_code == 302
    with client.session_transaction() as cookie:
        assert sessions.FULL_TOKEN_KEY not in cookie and "_user_id" not in cookie


def test_absolute_pending_expiry(app, user, clock):
    client = pending(app, user)
    clock[0] += timedelta(minutes=4, seconds=59)
    assert client.get(VERIFY).status_code == 200
    clock[0] += timedelta(seconds=1)
    assert client.get(VERIFY).location == LOGIN
    with client.session_transaction() as cookie:
        assert not any(key in cookie for key in sessions.PENDING_KEYS)


def test_cookie_not_refreshed_by_private_read(app, user, clock):
    client = complete(app, user, clock)
    assert app.config["SESSION_REFRESH_EACH_REQUEST"] is False
    # Le message flash de connexion peut être consommé une seule fois.
    client.get("/")
    name = app.config["SESSION_COOKIE_NAME"]
    before = client.get_cookie(name).value
    clock[0] += timedelta(minutes=10)
    response = client.get(PRIVATE)
    assert response.status_code == 200
    assert not any(header.startswith(name + "=") for header in response.headers.getlist("Set-Cookie"))
    assert client.get_cookie(name).value == before


@pytest.mark.parametrize("kind", ["malformed", "unknown", "wrong-account", "pending-token", "mixed-state"])
def test_invalid_full_identity_cleared(app, user, admin, clock, kind):
    client = complete(app, user, clock)
    other = pending(app, admin)
    pending_token = token(other, sessions.TOKEN_KEY)
    with client.session_transaction() as cookie:
        if kind == "malformed":
            cookie[sessions.FULL_TOKEN_KEY] = "invalid"
        elif kind == "unknown":
            cookie[sessions.FULL_TOKEN_KEY] = sessions.generate_session_token()
        elif kind == "wrong-account":
            cookie["_user_id"] = str(admin.id)
        elif kind == "pending-token":
            cookie[sessions.FULL_TOKEN_KEY] = pending_token
        else:
            cookie["pending_user_id"] = user.id
    assert client.get(PRIVATE).status_code == 302
    with client.session_transaction() as cookie:
        assert sessions.FULL_TOKEN_KEY not in cookie and "_user_id" not in cookie
        assert not any(key in cookie for key in sessions.PENDING_KEYS)


def test_future_created_session_denied(app, user, clock):
    client = complete(app, user, clock)
    clock[0] -= timedelta(seconds=1)
    assert client.get(PRIVATE).status_code == 302


def test_server_ttl_caps_bad_expiry(app, user, clock):
    client = complete(app, user, clock)
    value = token(client, sessions.FULL_TOKEN_KEY)
    with app.app_context():
        row_for(value).expires_at += timedelta(days=1)
        db.session.commit()
    clock[0] += timedelta(minutes=30)
    assert client.get(PRIVATE).status_code == 302


def test_revoke_current_only_and_replay(app, user, clock):
    first = complete(app, user, clock)
    clock[0] += timedelta(seconds=30)
    second = complete(app, user, clock)
    first_token = token(first, sessions.FULL_TOKEN_KEY)
    second_token = token(second, sessions.FULL_TOKEN_KEY)
    name = app.config["SESSION_COOKIE_NAME"]
    old_cookie = first.get_cookie(name).value
    # Appel direct du service; la route logout sera ajoutée en tâche 09.
    with app.test_request_context():
        session[sessions.FULL_TOKEN_KEY] = first_token
        assert sessions.revoke_current_sessions() == 1
        db.session.commit()
        assert sessions.revoke_current_sessions() == 0
        db.session.rollback()
    replay = app.test_client()
    replay.set_cookie(name, old_cookie)
    assert replay.get(PRIVATE).status_code == 302
    assert second.get(PRIVATE).status_code == 200
    with app.app_context():
        assert row_for(first_token).revoked_at is not None
        assert row_for(second_token).revoked_at is None


def test_revoke_pending_current_and_rollback(app, user, clock):
    client = pending(app, user)
    value = token(client, sessions.TOKEN_KEY)
    with app.test_request_context():
        session[sessions.TOKEN_KEY] = value
        assert sessions.revoke_current_sessions() == 1
        db.session.rollback()
    assert client.get(VERIFY).status_code == 200
    with app.test_request_context():
        session[sessions.TOKEN_KEY] = value
        assert sessions.revoke_current_sessions() == 1
        db.session.commit()
    assert client.get(VERIFY).location == LOGIN


def test_revoke_all_survives_reactivation(app, user, admin, clock):
    full = complete(app, user, clock)
    partial = pending(app, user)
    other = complete(app, admin, clock)
    with app.app_context():
        account = db.session.get(User, user.id)
        account.is_active = False
        assert sessions.revoke_user_sessions(user.id) == 2
        db.session.commit()
        account.is_active = True
        db.session.commit()
        assert sessions.revoke_user_sessions(user.id) == 0
        db.session.rollback()
    assert full.get(PRIVATE).status_code == 302
    assert partial.get(VERIFY).location == LOGIN
    assert other.get(PRIVATE).status_code == 200


def test_revoke_all_after_clock_rollback(app, user, clock):
    full = complete(app, user, clock)
    partial = pending(app, user)
    clock[0] -= timedelta(seconds=10)
    with app.app_context():
        assert sessions.revoke_user_sessions(user.id) == 2
        db.session.commit()
        rows = AuthSession.query.filter_by(user_id=user.id).all()
        assert all(row.revoked_at is not None and row.revoked_at >= row.created_at for row in rows)
    clock[0] += timedelta(seconds=11)
    assert full.get(PRIVATE).status_code == 302
    assert partial.get(VERIFY).location == LOGIN


def test_session_validation_without_request_fails_closed(app, user):
    with app.app_context():
        assert sessions.get_pending_session() is None
        assert sessions.get_authenticated_session(user.id) is None
        assert sessions.revoke_current_sessions() == 0
