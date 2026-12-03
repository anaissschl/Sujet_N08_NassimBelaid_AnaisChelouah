"""Déconnexion POST, CSRF et révocation durable des sessions."""
import re
from datetime import timedelta, timezone
from urllib.parse import urlsplit

import pyotp
import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import AuthSession, User
from app.modules.mfa import services as mfa_services
from app.security import auth_sessions as sessions
from app.security.encryption import decrypt_secret

LOGIN = '/auth/login'
VERIFY = '/mfa/verify'
SETUP = '/mfa/setup'
LOGOUT = '/auth/logout'
PROFILE = '/auth/profile'
PASSWORD = 'SyntheticTestPassword123!'


@pytest.fixture
def clock(app, monkeypatch):
    now = [sessions.utc_now().replace(microsecond=0)]
    monkeypatch.setattr(sessions, 'utc_now', lambda: now[0])
    monkeypatch.setattr(mfa_services, 'utc_now', lambda: now[0])
    app.config['SESSION_PROTECTION'] = 'strong'
    return now


def csrf(client, path):
    response = client.get(path)
    assert response.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', response.get_data(as_text=True))
    assert match
    return match.group(1)


def pending(app, account, endpoint=VERIFY):
    client = app.test_client()
    response = client.post(LOGIN, data={'email': account.email, 'password': PASSWORD,
                                       'csrf_token': csrf(client, LOGIN)})
    assert (response.status_code, response.location) == (303, endpoint)
    return client


def complete(app, account, clock):
    client = pending(app, account)
    with app.app_context():
        secret = decrypt_secret(db.session.get(User, account.id).mfa_secret_encrypted)
    code = pyotp.TOTP(secret).at(int(clock[0].replace(tzinfo=timezone.utc).timestamp()))
    response = client.post(VERIFY, data={'code': code, 'csrf_token': csrf(client, VERIFY)})
    assert (response.status_code, response.location) == (303, '/')
    return client


def token(client, key=sessions.FULL_TOKEN_KEY):
    with client.session_transaction() as cookie:
        return cookie[key]


def assert_revoked(app, value, expected=True):
    with app.app_context():
        row = AuthSession.query.filter_by(token_hash=sessions.hash_session_token(value)).one()
        assert (row.revoked_at is not None) == expected


def assert_signed_out(client):
    assert client.get('/__test__/identity').json == {'authenticated': False, 'role': None}
    response = client.get(PROFILE)
    assert response.status_code == 302
    assert urlsplit(response.location).path == LOGIN
    with client.session_transaction() as cookie:
        assert not any(key in cookie for key in (*sessions.PENDING_KEYS, sessions.FULL_TOKEN_KEY,
                                                  '_user_id', '_fresh', '_id', '_remember_seconds'))


def post_logout(client, path=PROFILE, **extra):
    return client.post(LOGOUT, data={'csrf_token': csrf(client, path), **extra})


@pytest.mark.parametrize('account_fixture', ['user', 'admin'])
def test_logout_real_mfa(app, request, clock, account_fixture):
    account = request.getfixturevalue(account_fixture)
    client = complete(app, account, clock)
    value = token(client)
    response = post_logout(client)
    assert (response.status_code, response.location) == (303, LOGIN)
    assert 'no-store' in response.headers['Cache-Control']
    assert_revoked(app, value)
    assert_signed_out(client)
    html = client.get(LOGIN).get_data(as_text=True)
    assert 'Vous avez été déconnecté.' in html
    assert 'action="/auth/logout"' not in html


def test_replayed_old_cookie_denied(app, user, clock):
    client = complete(app, user, clock)
    form_token = csrf(client, PROFILE)
    name = app.config['SESSION_COOKIE_NAME']
    old_cookie = client.get_cookie(name).value
    assert client.post(LOGOUT, data={'csrf_token': form_token}).status_code == 303
    replay = app.test_client()
    replay.set_cookie(name, old_cookie)
    assert_signed_out(replay)


def test_other_device_unaffected(app, user, clock):
    first = complete(app, user, clock)
    clock[0] += timedelta(seconds=30)
    second = complete(app, user, clock)
    other_token = token(second)
    assert post_logout(first).status_code == 303
    assert_revoked(app, other_token, False)
    assert second.get(PROFILE).status_code == 200


@pytest.mark.parametrize('enabled', [True, False])
def test_cancel_pending_mfa(app, user, clock, enabled):
    endpoint = VERIFY if enabled else SETUP
    if not enabled:
        with app.app_context():
            db.session.get(User, user.id).mfa_enabled = False
            db.session.commit()
    client = pending(app, user, endpoint)
    value = token(client, sessions.TOKEN_KEY)
    form_token = csrf(client, endpoint)
    name = app.config['SESSION_COOKIE_NAME']
    old_cookie = client.get_cookie(name).value
    response = client.post(LOGOUT, data={'csrf_token': form_token})
    assert (response.status_code, response.location) == (303, LOGIN)
    assert_revoked(app, value)
    assert_signed_out(client)
    replay = app.test_client()
    replay.set_cookie(name, old_cookie)
    assert replay.get(endpoint).location == LOGIN
    with app.app_context():
        assert db.session.get(User, user.id).mfa_enabled == enabled
        assert AuthSession.query.filter_by(state='AUTHENTICATED').count() == 0


@pytest.mark.parametrize('bad_csrf', [None, 'forged-token'])
def test_logout_csrf_required(app, user, clock, bad_csrf):
    client = complete(app, user, clock)
    value = token(client)
    csrf(client, PROFILE)
    data = {} if bad_csrf is None else {'csrf_token': bad_csrf}
    assert client.post(LOGOUT, data=data).status_code == 400
    assert_revoked(app, value, False)
    assert client.get(PROFILE).status_code == 200


def test_get_logout_cannot_revoke(app, user, clock):
    client = complete(app, user, clock)
    value = token(client)
    assert client.get(LOGOUT).status_code == 405
    assert_revoked(app, value, False)
    assert client.get(PROFILE).status_code == 200


def test_logout_is_idempotent(app, user, clock):
    client = complete(app, user, clock)
    value = token(client)
    assert post_logout(client).status_code == 303
    with app.app_context():
        first = AuthSession.query.filter_by(token_hash=sessions.hash_session_token(value)).one().revoked_at
    clock[0] += timedelta(seconds=1)
    assert post_logout(client, LOGIN).status_code == 303
    with app.app_context():
        assert AuthSession.query.filter_by(token_hash=sessions.hash_session_token(value)).one().revoked_at == first
    assert_signed_out(client)


def test_rollback_on_commit_failure(app, user, clock, monkeypatch):
    client = complete(app, user, clock)
    value = token(client)
    form_token = csrf(client, PROFILE)
    def fail_commit():
        raise SQLAlchemyError('synthetic commit failure')
    with monkeypatch.context() as patch:
        patch.setattr(db.session, 'commit', fail_commit)
        response = client.post(LOGOUT, data={'csrf_token': form_token})
    assert response.status_code == 500
    assert 'Vous avez été déconnecté.' not in response.get_data(as_text=True)
    assert_revoked(app, value, False)
    assert client.get(PROFILE).status_code == 200


def test_logout_expired_cookie_still_revoked(app, user, clock):
    client = complete(app, user, clock)
    value = token(client)
    form_token = csrf(client, PROFILE)
    clock[0] += timedelta(minutes=30)
    assert client.post(LOGOUT, data={'csrf_token': form_token}).status_code == 303
    assert_revoked(app, value)
    assert_signed_out(client)


def test_remember_cookie_removed(app, user, clock):
    client = complete(app, user, clock)
    name = app.config.get('REMEMBER_COOKIE_NAME', 'remember_token')
    client.set_cookie(name, 'obsolete-cookie')
    response = post_logout(client)
    assert response.status_code == 303
    assert client.get_cookie(name) is None
    assert_signed_out(client)


def test_logout_ignores_external_redirect_and_account_id(app, user, admin, clock):
    client = complete(app, user, clock)
    other = complete(app, admin, clock)
    other_token = token(other)
    response = post_logout(client, next='https://example.invalid', user_id=admin.id)
    assert (response.status_code, response.location) == (303, LOGIN)
    assert_revoked(app, other_token, False)
    assert other.get(PROFILE).status_code == 200


def test_logout_forms_in_navigation_and_profile(app, user, clock):
    client = complete(app, user, clock)
    home = client.get('/').get_data(as_text=True)
    profile = client.get(PROFILE).get_data(as_text=True)
    assert 'action="/auth/logout"' in home and 'Se déconnecter' in home
    assert profile.count('action="/auth/logout"') == 2
    assert 'Fermer cette session' in profile
    assert re.search(r'<form method="post" action="/auth/logout"[^>]*>\s*<input type="hidden" name="csrf_token" value="[^\"]+"', profile)
    assert 'action="/auth/logout"' not in app.test_client().get('/').get_data(as_text=True)
