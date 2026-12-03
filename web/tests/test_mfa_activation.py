"""Activation réelle via HTTP : aucun client Flask-Login simulé ici."""
import re
from datetime import timedelta, timezone
from html import unescape

import pyotp
import pytest
from flask_login import login_required
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import AuthSession, SessionState, User
from app.modules.auth.services import register_user
from app.modules.mfa import services
from app.security import auth_sessions
from app.security.encryption import decrypt_secret

LOGIN = "/auth/login"
SETUP = "/mfa/setup"
PASSWORD = "SyntheticTestPassword123!"
EMAIL = "activation@example.com"


def csrf(client, path, ip="127.0.0.1"):
    page = client.get(path, environ_overrides={"REMOTE_ADDR": ip})
    assert page.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^\"]+)"', page.get_data(as_text=True))
    assert match
    return match.group(1)


def login(client, ip="127.0.0.1"):
    return client.post(LOGIN, data={"email": EMAIL, "password": PASSWORD,
                                   "csrf_token": csrf(client, LOGIN, ip)},
                       environ_overrides={"REMOTE_ADDR": ip})


def submit(client, code, token, ip="127.0.0.1"):
    return client.post(SETUP, data={"action": "activate", "code": code, "csrf_token": token},
                       environ_overrides={"REMOTE_ADDR": ip})


@pytest.fixture
def pending(app, client, monkeypatch):
    # Horloge stable pour éviter des échecs à la frontière des 30 secondes.
    now = auth_sessions.utc_now()
    monkeypatch.setattr(auth_sessions, "utc_now", lambda: now)
    monkeypatch.setattr(services, "utc_now", lambda: now)
    app.config["SESSION_PROTECTION"] = "strong"
    @app.get("/__test__/activation-private")
    @login_required
    def private_page():
        return "PRIVATE"
    with app.app_context():
        uid = register_user("activation", EMAIL, PASSWORD).id
    assert login(client).location == SETUP
    response = client.post(SETUP, data={"csrf_token": csrf(client, SETUP)})
    assert response.status_code == 303
    with app.app_context():
        secret = decrypt_secret(db.session.get(User, uid).mfa_secret_encrypted)
    step = int(now.replace(tzinfo=timezone.utc).timestamp()) // 30
    code = pyotp.TOTP(secret).at(step * 30)
    return uid, now, secret, step, code


def assert_not_activated(app, client, uid):
    with app.app_context():
        user = db.session.get(User, uid)
        assert not user.mfa_enabled
        assert user.mfa_last_used_step is None
        assert AuthSession.query.filter_by(state=SessionState.AUTHENTICATED.value).count() == 0
    assert client.get("/__test__/identity").json["authenticated"] is False


def test_activation_success(app, client, pending):
    uid, now, secret, step, code = pending
    assert client.get("/__test__/activation-private").status_code == 302
    token = csrf(client, SETUP)
    with client.session_transaction() as cookie:
        old_token = cookie[auth_sessions.TOKEN_KEY]
    response = submit(client, code, token)
    assert response.status_code == 303 and response.location == "/"
    with client.session_transaction() as cookie:
        new_token = cookie[auth_sessions.FULL_TOKEN_KEY]
        assert new_token != old_token and cookie.permanent
        assert cookie["_user_id"] == str(uid)
        assert not any(k in cookie for k in auth_sessions.PENDING_KEYS)
        assert secret not in str(dict(cookie))
    with app.app_context():
        account = db.session.get(User, uid)
        assert account.mfa_enabled and account.mfa_last_used_step == step
        assert decrypt_secret(account.mfa_secret_encrypted) == secret
        previous = AuthSession.query.filter_by(token_hash=auth_sessions.hash_session_token(old_token)).one()
        assert previous.revoked_at is not None
        full = AuthSession.query.filter_by(state=SessionState.AUTHENTICATED.value).one()
        assert full.token_hash == auth_sessions.hash_session_token(new_token)
        assert full.expires_at - full.created_at == timedelta(minutes=30)
    assert client.get("/__test__/identity").json == {"authenticated": True, "role": "USER"}
    assert client.get("/__test__/activation-private").status_code == 200
    assert client.get(SETUP).status_code == 403
    assert secret not in client.get("/").get_data(as_text=True)


@pytest.mark.parametrize("invalid", ["", "12345", "1234567", "abcdef", "１２３４５６"])
def test_activation_rejects_bad_format(app, client, pending, invalid):
    uid, *_ = pending
    assert submit(client, invalid, csrf(client, SETUP)).status_code == 400
    assert_not_activated(app, client, uid)


def test_activation_rejects_wrong_code(app, client, pending):
    uid, _, _, _, code = pending
    wrong = f"{(int(code) + 1) % 1000000:06d}"
    response = submit(client, wrong, csrf(client, SETUP))
    assert response.status_code == 401
    assert "Code incorrect ou expiré" in unescape(response.get_data(as_text=True))
    assert f'value="{wrong}"' not in response.get_data(as_text=True)
    assert_not_activated(app, client, uid)


def test_activation_rejects_previous_step(app, client, pending):
    uid, _, secret, step, current = pending
    old = pyotp.TOTP(secret).at((step - 1) * 30)
    # La collision de deux codes numériques est possible; tester un ancien
    # pas distinct dans ce cas exceptionnel.
    if old == current:
        old = f"{(int(current) + 1) % 1000000:06d}"
    assert submit(client, old, csrf(client, SETUP)).status_code == 401
    assert_not_activated(app, client, uid)


def test_activation_requires_csrf(app, client, pending):
    uid, _, _, _, code = pending
    assert submit(client, code, "invalid-token").status_code == 400
    assert_not_activated(app, client, uid)


@pytest.mark.parametrize("reason", ["expired", "revoked", "disabled"])
def test_activation_rejects_invalid_pending(app, client, pending, reason):
    uid, now, _, _, code = pending
    token = csrf(client, SETUP)
    with app.app_context():
        row = AuthSession.query.one()
        if reason == "expired":
            row.created_at = now - timedelta(minutes=6)
            row.expires_at = now - timedelta(minutes=1)
        elif reason == "revoked":
            row.revoked_at = now
        else:
            db.session.get(User, uid).is_active = False
        db.session.commit()
    response = submit(client, code, token)
    assert response.status_code == 303 and response.location == LOGIN
    assert_not_activated(app, client, uid)


def test_activation_replay_old_cookie(app, client, pending):
    uid, _, _, _, code = pending
    csrf_value = csrf(client, SETUP)
    name = app.config["SESSION_COOKIE_NAME"]
    old_cookie = client.get_cookie(name).value
    assert submit(client, code, csrf_value).status_code == 303
    replay = app.test_client()
    replay.set_cookie(name, old_cookie)
    response = submit(replay, code, csrf_value)
    assert response.status_code == 303 and response.location == LOGIN
    assert replay.get("/__test__/identity").json["authenticated"] is False
    with app.app_context():
        assert AuthSession.query.filter_by(state="AUTHENTICATED").count() == 1


def test_activation_rolls_back_all_changes(app, client, pending, monkeypatch):
    uid, _, _, _, code = pending
    def fail(*args, **kwargs):
        raise SQLAlchemyError("synthetic failure")
    monkeypatch.setattr(services, "stage_authenticated_session", fail)
    response = submit(client, code, csrf(client, SETUP))
    assert response.status_code == 500
    assert_not_activated(app, client, uid)
    with app.app_context():
        assert AuthSession.query.one().revoked_at is None


@pytest.mark.parametrize("reason", ["expired", "revoked", "disabled", "missing-token"])
def test_completed_session_requires_live_server_record(app, client, pending, reason):
    uid, now, _, _, code = pending
    assert submit(client, code, csrf(client, SETUP)).status_code == 303
    if reason == "missing-token":
        with client.session_transaction() as cookie:
            cookie.pop(auth_sessions.FULL_TOKEN_KEY)
    else:
        with app.app_context():
            full = AuthSession.query.filter_by(state="AUTHENTICATED").one()
            if reason == "expired":
                full.created_at = now - timedelta(minutes=31)
                full.expires_at = now - timedelta(minutes=1)
            elif reason == "revoked":
                full.revoked_at = now
            else:
                db.session.get(User, uid).is_active = False
            db.session.commit()
    assert client.get("/__test__/identity").json["authenticated"] is False
    assert client.get("/__test__/activation-private").status_code == 302


def test_activation_account_limit_across_ips(app, client, pending):
    uid, _, _, _, code = pending
    wrong = f"{(int(code) + 1) % 1000000:06d}"
    token = csrf(client, SETUP)
    # La génération initiale a déjà consommé une tentative du compte.
    for i in range(9):
        assert submit(client, wrong, token, f"192.0.2.{i+1}").status_code == 401
    assert submit(client, code, token, "192.0.2.100").status_code == 429
    assert_not_activated(app, client, uid)


def test_activation_revokes_other_pending_sessions(app, client, pending):
    uid, _, _, _, code = pending
    other = app.test_client()
    assert login(other).location == SETUP
    assert submit(client, code, csrf(client, SETUP)).status_code == 303
    assert other.get(SETUP).location == LOGIN
    with app.app_context():
        rows = AuthSession.query.filter_by(state="PENDING").all()
        assert len(rows) == 2 and all(row.revoked_at is not None for row in rows)
