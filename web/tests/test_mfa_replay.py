"""Tests anti-rejeu sur SQLite fichier et via les vraies routes HTTP."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Lock

import pyotp
import pytest
from cryptography.fernet import Fernet
from flask_login import current_user
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError

from app import create_app
from app.extensions import db
from app.models import AuthSession, User
from app.modules.auth.services import register_user
from app.modules.mfa import services
from app.security import auth_sessions
from app.security.encryption import encrypt_secret

LOGIN = "/auth/login"
VERIFY = "/mfa/verify"
SETUP = "/mfa/setup"
PASSWORD = "SyntheticReplayPassword123!"


@pytest.fixture
def race_env(tmp_path, monkeypatch):
    # Une vraie base fichier, indépendante des données locales et des autres tests.
    path = tmp_path / "mfa-replay.sqlite3"
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-replay-secret",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{path.as_posix()}",
        "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"timeout": 10}},
        "SESSION_COOKIE_SECURE": False,
        "SESSION_PROTECTION": "strong",
        "RATELIMIT_STORAGE_URI": "memory://",
    })
    clock = [datetime(2026, 12, 3, 12, 0, 5)]
    monkeypatch.setattr(auth_sessions, "utc_now", lambda: clock[0])
    monkeypatch.setattr(services, "utc_now", lambda: clock[0])

    @app.get("/__test__/replay-identity")
    def identity():
        return {"authenticated": current_user.is_authenticated}

    with app.app_context():
        db.create_all()
    yield app, clock
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def step_at(now):
    return int(now.replace(tzinfo=timezone.utc).timestamp()) // 30


def code_at(secret, now):
    return pyotp.TOTP(secret).at(step_at(now) * 30)


def make_account(app, clock, name="replay_user", *, enabled=True, secret=None):
    secret = secret or pyotp.random_base32()
    email = f"{name}@example.com"
    with app.app_context():
        user = register_user(name, email, PASSWORD)
        user.mfa_secret_encrypted = encrypt_secret(secret)
        user.mfa_enabled = enabled
        user.mfa_last_used_step = step_at(clock[0]) - 1 if enabled else None
        db.session.commit()
        uid = user.id
    return uid, email, secret


def csrf(client, path):
    response = client.get(path)
    assert response.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^\"]+)"', response.get_data(as_text=True))
    assert match
    return match.group(1)


def login(app, email, path=VERIFY):
    client = app.test_client()
    response = client.post(LOGIN, data={
        "email": email, "password": PASSWORD, "csrf_token": csrf(client, LOGIN),
    })
    assert (response.status_code, response.location) == (303, path)
    return client


def submit(client, code, token, path=VERIFY):
    data = {"code": code, "csrf_token": token}
    if path == SETUP:
        data["action"] = "activate"
    response = client.post(path, data=data)
    return response.status_code, response.location


def authenticated(client):
    return client.get("/__test__/replay-identity").json["authenticated"]


def snapshot(app, uid):
    with app.app_context():
        user = db.session.get(User, uid)
        rows = AuthSession.query.filter_by(user_id=uid).all()
        return (user.mfa_enabled, user.mfa_last_used_step,
                user.mfa_secret_encrypted,
                sum(s.state == "AUTHENTICATED" and s.revoked_at is None for s in rows),
                sum(s.state == "PENDING" and s.revoked_at is None for s in rows),
                sum(s.state == "PENDING" and s.revoked_at is not None for s in rows))


def parallel_submit(monkeypatch, requests):
    """Forcer les deux demandes à atteindre la première écriture ensemble.

    Le service a déjà vérifié les deux codes et terminé ses lectures avant
    d'appeler live_pending_conditions. Aucun faux UPDATE ou commit ici.
    """
    barrier = Barrier(2, timeout=10)
    lock = Lock()
    connections = []
    original = services.live_pending_conditions

    def synchronize(*args, **kwargs):
        # Réserver une connexion physique distincte dans chaque thread.
        connection = db.session.connection().connection.driver_connection
        with lock:
            connections.append(connection)
        barrier.wait()
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(services, "live_pending_conditions", synchronize)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(submit, *args) for args in requests]
            results = [future.result(timeout=25) for future in futures]
    assert len(connections) == 2 and connections[0] is not connections[1]
    return results


def assert_single_winner(results, clients):
    assert results.count((303, "/")) == 1
    winner = results.index((303, "/"))
    assert authenticated(clients[winner]) is True
    assert authenticated(clients[1 - winner]) is False
    return 1 - winner


def test_parallel_same_step_two_pending_sessions(race_env, monkeypatch):
    app, clock = race_env
    uid, email, secret = make_account(app, clock)
    before = snapshot(app, uid)
    clients = [login(app, email), login(app, email)]
    code = code_at(secret, clock[0])
    results = parallel_submit(monkeypatch, [
        (client, code, csrf(client, VERIFY)) for client in clients
    ])
    loser = assert_single_winner(results, clients)
    assert results[loser] == (401, None)
    assert snapshot(app, uid) == (True, step_at(clock[0]), before[2], 1, 1, 1)

    # Le perdant peut encore utiliser sa session partielle avec un pas ultérieur.
    clock[0] += timedelta(seconds=30)
    client = clients[loser]
    assert submit(client, code_at(secret, clock[0]), csrf(client, VERIFY)) == (303, "/")
    assert authenticated(client)
    assert snapshot(app, uid) == (True, step_at(clock[0]), before[2], 2, 0, 2)


def test_parallel_same_pending_cookie(race_env, monkeypatch):
    app, clock = race_env
    uid, email, secret = make_account(app, clock)
    before = snapshot(app, uid)
    first = login(app, email)
    token = csrf(first, VERIFY)
    second = app.test_client()
    name = app.config["SESSION_COOKIE_NAME"]
    second.set_cookie(name, first.get_cookie(name).value)
    code = code_at(secret, clock[0])
    results = parallel_submit(monkeypatch, [(first, code, token), (second, code, token)])
    loser = assert_single_winner(results, [first, second])
    assert results[loser] == (303, LOGIN)
    assert snapshot(app, uid) == (True, step_at(clock[0]), before[2], 1, 0, 1)


def test_parallel_activation_two_pending_sessions(race_env, monkeypatch):
    app, clock = race_env
    uid, email, secret = make_account(app, clock, enabled=False)
    before = snapshot(app, uid)
    clients = [login(app, email, SETUP), login(app, email, SETUP)]
    code = code_at(secret, clock[0])
    results = parallel_submit(monkeypatch, [
        (client, code, csrf(client, SETUP), SETUP) for client in clients
    ])
    loser = assert_single_winner(results, clients)
    assert results[loser] == (303, LOGIN)
    assert snapshot(app, uid) == (True, step_at(clock[0]), before[2], 1, 0, 2)


def test_parallel_identical_code_different_accounts(race_env, monkeypatch):
    app, clock = race_env
    # Même secret uniquement dans cette fixture synthétique pour forcer le même code.
    shared = pyotp.random_base32()
    accounts = [make_account(app, clock, name=f"replay_{i}", secret=shared) for i in range(2)]
    clients = [login(app, account[1]) for account in accounts]
    code = code_at(shared, clock[0])
    results = parallel_submit(monkeypatch, [
        (client, code, csrf(client, VERIFY)) for client in clients
    ])
    assert results == [(303, "/"), (303, "/")]
    assert all(authenticated(client) for client in clients)
    for uid, _, _ in accounts:
        enabled, last, _, full, pending, revoked = snapshot(app, uid)
        assert (enabled, last, full, pending, revoked) == (True, step_at(clock[0]), 1, 0, 1)


def test_clock_rollback_does_not_lower_watermark(race_env):
    app, clock = race_env
    uid, email, secret = make_account(app, clock)
    accepted_step = step_at(clock[0])
    first = login(app, email)
    assert submit(first, code_at(secret, clock[0]), csrf(first, VERIFY)) == (303, "/")
    clock[0] -= timedelta(seconds=30)
    second = login(app, email)
    assert submit(second, code_at(secret, clock[0]), csrf(second, VERIFY)) == (401, None)
    assert not authenticated(second)
    assert snapshot(app, uid)[1] == accepted_step
    clock[0] += timedelta(seconds=30)
    assert submit(second, code_at(secret, clock[0]), csrf(second, VERIFY)) == (401, None)
    assert snapshot(app, uid)[1] == accepted_step
    clock[0] += timedelta(seconds=30)
    assert submit(second, code_at(secret, clock[0]), csrf(second, VERIFY)) == (303, "/")
    assert snapshot(app, uid)[1] == accepted_step + 1


def test_rollback_after_full_session_insert_allows_retry(race_env, monkeypatch):
    app, clock = race_env
    uid, email, secret = make_account(app, clock)
    client = login(app, email)
    before = snapshot(app, uid)
    token = csrf(client, VERIFY)
    original = services.stage_authenticated_session

    def fail_after_insert(*args, **kwargs):
        original(*args, **kwargs)
        db.session.flush()  # INSERT réel, pas encore commité.
        raise SQLAlchemyError("synthetic rollback after insert")

    with monkeypatch.context() as patch:
        patch.setattr(services, "stage_authenticated_session", fail_after_insert)
        assert submit(client, code_at(secret, clock[0]), token) == (500, None)
    assert snapshot(app, uid) == before
    assert not authenticated(client)
    assert submit(client, code_at(secret, clock[0]), csrf(client, VERIFY)) == (303, "/")
    assert snapshot(app, uid)[3:] == (1, 0, 1)


def advance_after_pending_update(app, clock, delta):
    """Simuler un changement de temps pendant la prise du verrou d'écriture."""
    with app.app_context():
        engine = db.engine
    triggered = []

    def after_update(conn, cursor, statement, parameters, context, executemany):
        if not triggered and statement.lstrip().upper().startswith("UPDATE AUTH_SESSIONS"):
            triggered.append(True)
            clock[0] += delta

    event.listen(engine, "after_cursor_execute", after_update)
    return engine, after_update, triggered


def test_step_changes_during_write(race_env):
    app, clock = race_env
    uid, email, secret = make_account(app, clock)
    client = login(app, email)
    before = snapshot(app, uid)
    token = csrf(client, VERIFY)
    old_code = code_at(secret, clock[0])
    engine, listener, triggered = advance_after_pending_update(app, clock, timedelta(seconds=30))
    try:
        assert submit(client, old_code, token) == (401, None)
    finally:
        event.remove(engine, "after_cursor_execute", listener)
    assert triggered
    assert snapshot(app, uid) == before
    assert not authenticated(client)
    assert submit(client, code_at(secret, clock[0]), csrf(client, VERIFY)) == (303, "/")


def test_pending_expires_during_write(race_env):
    app, clock = race_env
    now = clock[0]
    clock[0] = now - timedelta(seconds=299)
    uid, email, secret = make_account(app, clock)
    client = login(app, email)
    clock[0] = now  # Encore une seconde avant expiration.
    before = snapshot(app, uid)
    token = csrf(client, VERIFY)
    code = code_at(secret, clock[0])
    engine, listener, triggered = advance_after_pending_update(app, clock, timedelta(seconds=2))
    try:
        assert submit(client, code, token) == (303, LOGIN)
    finally:
        event.remove(engine, "after_cursor_execute", listener)
    assert triggered
    assert step_at(clock[0]) == step_at(now)  # Seule la session a expiré.
    assert snapshot(app, uid) == before
    assert not authenticated(client)
