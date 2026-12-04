"""Révocation administrative réelle : HTTP, SQLite fichier et concurrence."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone
from threading import Event

import pyotp
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import inspect

from app import create_app
from app.extensions import db
from app.models import AuthSession, Role, User
from app.modules.admin import services as admin_services
from app.modules.auth import routes as auth_routes
from app.modules.auth.services import register_user
from app.modules.mfa import services as mfa_services
from app.security import auth_sessions as sessions
from app.security.encryption import encrypt_secret

PASSWORD = "SyntheticAdminRacePassword123!"
LOGIN = "/auth/login"
VERIFY = "/mfa/verify"
PROFILE = "/auth/profile"
EVALUATION = "/evaluation/"


@pytest.fixture
def env(tmp_path, monkeypatch):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "synthetic-admin-integration-signing-key",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'admin.sqlite3').as_posix()}",
        "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"timeout": 10}},
        "SESSION_COOKIE_SECURE": False,
        "RATELIMIT_STORAGE_URI": "memory://",
        "SECULOG_ENV": "test", "EVALUATION_MOCK_ENABLED": True,
        "EVALUATION_MOCK_SCENARIO": "medium",
    })
    now = sessions.utc_now()
    clock = [now.replace(second=now.second // 30 * 30 + 5, microsecond=0)]
    monkeypatch.setattr(sessions, "utc_now", lambda: clock[0])
    monkeypatch.setattr(mfa_services, "utc_now", lambda: clock[0])
    accounts = {}
    with app.app_context():
        db.create_all()
        for name, role in [("race_user", Role.USER), ("race_admin", Role.ADMIN)]:
            user = register_user(name, f"{name}@example.com", PASSWORD)
            secret = pyotp.random_base32()
            user.role = role.value
            user.mfa_secret_encrypted = encrypt_secret(secret)
            user.mfa_enabled = True
            db.session.commit()
            accounts[role.value] = (user.id, user.email, secret)
    yield app, clock, accounts
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def csrf(client, path):
    page = client.get(path)
    assert page.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.get_data(as_text=True))
    assert match is not None
    return match.group(1)


def credentials(client, account):
    return {"email": account[1], "password": PASSWORD, "csrf_token": csrf(client, LOGIN)}


def pending(app, account):
    client = app.test_client()
    response = client.post(LOGIN, data=credentials(client, account))
    assert (response.status_code, response.location) == (303, VERIFY)
    return client


def totp(account, clock):
    return pyotp.TOTP(account[2]).at(int(clock[0].replace(tzinfo=timezone.utc).timestamp()))


def full(app, clock, account):
    client = pending(app, account)
    response = client.post(VERIFY, data={"csrf_token": csrf(client, VERIFY), "code": totp(account, clock)})
    assert (response.status_code, response.location) == (303, "/")
    assert client.get(PROFILE).status_code == 200
    clock[0] += timedelta(seconds=30)
    return client


def change_status(admin, account, active):
    path = f"/admin/users/{account[0]}/status"
    token = csrf(admin, "/admin/")
    return admin.post(path, data={"csrf_token": token, "is_active": "1" if active else "0"})


def state(app, account):
    with app.app_context():
        user = db.session.get(User, account[0])
        rows = AuthSession.query.filter_by(user_id=user.id).order_by(AuthSession.id).all()
        return user.is_active, user.auth_epoch, tuple((s.id, s.state, s.revoked_at) for s in rows)


def assert_no_live(app, account, *, active, epoch):
    actual_active, actual_epoch, rows = state(app, account)
    assert (actual_active, actual_epoch) == (active, epoch)
    assert all(row[2] is not None for row in rows)


def test_real_disable_reactivate_invalidates_all_browsers(env):
    app, clock, accounts = env
    account = accounts["USER"]
    admin = full(app, clock, accounts["ADMIN"])
    first = full(app, clock, account)
    second = full(app, clock, account)
    partial = pending(app, account)
    name = app.config["SESSION_COOKIE_NAME"]
    cookies = [client.get_cookie(name).value for client in (first, second, partial)]
    assert first.get(EVALUATION).status_code == 200
    assert first.get("/admin/").status_code == 403
    assert change_status(admin, account, False).status_code == 303
    assert_no_live(app, account, active=False, epoch=1)
    for client in (first, second):
        assert client.get(PROFILE).status_code == 302
        assert client.get(EVALUATION).status_code == 302
    assert partial.get(VERIFY).location == LOGIN
    assert change_status(admin, account, True).status_code == 303
    assert_no_live(app, account, active=True, epoch=2)
    for index, value in enumerate(cookies):
        replay = app.test_client()
        replay.set_cookie(name, value)
        if index == 2:
            assert replay.get(VERIFY).location == LOGIN
        else:
            assert replay.get(PROFILE).status_code == 302
            assert replay.get(EVALUATION).status_code == 302
    assert full(app, clock, account).get(EVALUATION).status_code == 200
    assert admin.get("/admin/").status_code == 200


def test_repeated_status_does_not_increment_epoch(env):
    app, clock, accounts = env
    account = accounts["USER"]
    admin = full(app, clock, accounts["ADMIN"])
    client = full(app, clock, account)
    before = state(app, account)
    assert change_status(admin, account, True).status_code == 303
    assert state(app, account) == before
    assert client.get(PROFILE).status_code == 200
    assert change_status(admin, account, False).status_code == 303
    disabled = state(app, account)
    assert change_status(admin, account, False).status_code == 303
    assert state(app, account) == disabled


@pytest.mark.parametrize("reactivate", [False, True])
def test_disable_during_verified_password_before_session(env, monkeypatch, reactivate):
    app, clock, accounts = env
    account = accounts["USER"]
    admin = full(app, clock, accounts["ADMIN"])
    client = app.test_client()
    data = credentials(client, account)
    ready, resume = Event(), Event()
    original = auth_routes.start_pending_auth

    def pause(**proof):
        ready.set()
        assert resume.wait(15)
        return original(**proof)

    monkeypatch.setattr(auth_routes, "start_pending_auth", pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, LOGIN, data=data)
        try:
            assert ready.wait(15)
            assert change_status(admin, account, False).status_code == 303
            if reactivate:
                assert change_status(admin, account, True).status_code == 303
        finally:
            resume.set()
        response = future.result(timeout=20)
    assert response.status_code == 401
    with client.session_transaction() as cookie:
        assert sessions.TOKEN_KEY not in cookie and "_user_id" not in cookie
    assert state(app, account) == (reactivate, 2 if reactivate else 1, ())


def test_disable_after_pending_commit_before_cookie_response(env, monkeypatch):
    app, clock, accounts = env
    account = accounts["USER"]
    admin = full(app, clock, accounts["ADMIN"])
    client = app.test_client()
    data = credentials(client, account)
    ready, resume = Event(), Event()
    original = auth_routes.start_pending_auth

    def pause(**proof):
        result = original(**proof)
        ready.set()
        assert resume.wait(15)
        return result

    monkeypatch.setattr(auth_routes, "start_pending_auth", pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, LOGIN, data=data)
        try:
            assert ready.wait(15)
            assert change_status(admin, account, False).status_code == 303
            assert change_status(admin, account, True).status_code == 303
        finally:
            resume.set()
        assert future.result(timeout=20).status_code == 303
    assert_no_live(app, account, active=True, epoch=2)
    assert client.get(VERIFY).location == LOGIN


def test_disable_during_totp_before_consumption(env, monkeypatch):
    app, clock, accounts = env
    account = accounts["USER"]
    admin = full(app, clock, accounts["ADMIN"])
    client = pending(app, account)
    data = {"csrf_token": csrf(client, VERIFY), "code": totp(account, clock)}
    ready, resume = Event(), Event()
    original = mfa_services.live_pending_conditions

    def pause(*args):
        ready.set()
        assert resume.wait(15)
        return original(*args)

    monkeypatch.setattr(mfa_services, "live_pending_conditions", pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, VERIFY, data=data)
        try:
            assert ready.wait(15)
            assert change_status(admin, account, False).status_code == 303
            assert change_status(admin, account, True).status_code == 303
        finally:
            resume.set()
        response = future.result(timeout=20)
    assert (response.status_code, response.location) == (303, LOGIN)
    assert_no_live(app, account, active=True, epoch=2)
    assert client.get(PROFILE).status_code == 302


def test_real_revocation_rollback_restores_status_epoch_and_sessions(env, monkeypatch):
    app, clock, accounts = env
    account = accounts["USER"]
    admin = full(app, clock, accounts["ADMIN"])
    client = full(app, clock, account)
    before = state(app, account)

    def fail_after_revocation(user_id):
        assert sessions.revoke_user_sessions(user_id) == 1
        raise RuntimeError("synthetic failure after revocation")

    monkeypatch.setattr(admin_services, "_load_session_revoker", lambda: fail_after_revocation)
    response = change_status(admin, account, False)
    assert response.status_code == 500
    assert b"synthetic failure" not in response.data
    assert state(app, account) == before
    assert client.get(PROFILE).status_code == 200


def test_init_db_migrates_existing_database_once(env):
    app, clock, accounts = env
    account = accounts["USER"]
    client = full(app, clock, account)
    with app.app_context():
        before = db.session.get(User, account[0]).password_hash
        db.session.rollback()
        # Reconstituer le schéma précédent sans perdre les comptes/sessions.
        with db.engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE users DROP COLUMN auth_epoch")
    runner = app.test_cli_runner()
    result = runner.invoke(args=["init-db"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        assert "auth_epoch" in {c["name"] for c in inspect(db.engine).get_columns("users")}
        assert db.session.get(User, account[0]).password_hash == before
    assert_no_live(app, account, active=True, epoch=0)
    assert client.get(PROFILE).status_code == 302
    fresh = full(app, clock, account)
    before_second_run = state(app, account)
    result = runner.invoke(args=["init-db"])
    assert result.exit_code == 0, result.output
    assert state(app, account) == before_second_run
    assert fresh.get(PROFILE).status_code == 200
