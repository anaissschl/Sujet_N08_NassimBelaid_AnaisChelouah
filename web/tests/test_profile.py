"""Profil en lecture seule : accès, confidentialité et parcours réel MFA."""
import re
from datetime import timedelta, timezone
from urllib.parse import urlsplit

import pyotp
import pytest

from app.extensions import db
from app.models import AuthSession, User
from app.modules.mfa import services as mfa_services
from app.security import auth_sessions as sessions
from app.security.encryption import decrypt_secret

PROFILE = '/auth/profile'
LOGIN = '/auth/login'
VERIFY = '/mfa/verify'
PASSWORD = 'SyntheticTestPassword123!'


def csrf(client, path):
    response = client.get(path)
    assert response.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', response.get_data(as_text=True))
    assert match
    return match.group(1)


def assert_login_required(response):
    assert response.status_code == 302
    assert urlsplit(response.location).path == LOGIN


def pending(app, account):
    client = app.test_client()
    response = client.post(LOGIN, data={'email': account.email, 'password': PASSWORD,
                                       'csrf_token': csrf(client, LOGIN)})
    assert (response.status_code, response.location) == (303, VERIFY)
    return client


@pytest.fixture
def clock(app, monkeypatch):
    now = [sessions.utc_now().replace(microsecond=0)]
    monkeypatch.setattr(sessions, 'utc_now', lambda: now[0])
    monkeypatch.setattr(mfa_services, 'utc_now', lambda: now[0])
    app.config['SESSION_PROTECTION'] = 'strong'
    return now


def complete(app, account, clock):
    client = pending(app, account)
    with app.app_context():
        secret = decrypt_secret(db.session.get(User, account.id).mfa_secret_encrypted)
    code = pyotp.TOTP(secret).at(int(clock[0].replace(tzinfo=timezone.utc).timestamp()))
    response = client.post(VERIFY, data={'code': code, 'csrf_token': csrf(client, VERIFY)})
    assert (response.status_code, response.location) == (303, '/')
    return client


def test_anonymous_profile_denied(client):
    assert_login_required(client.get(PROFILE))
    assert b'href="/auth/profile"' not in client.get('/').data


def test_pending_profile_denied(app, user, clock):
    client = pending(app, user)
    denied = client.get(PROFILE)
    assert denied.status_code == 401
    assert "Location" not in denied.headers
    assert b'href="/auth/profile"' not in client.get('/').data
    assert client.get(VERIFY).status_code == 200


@pytest.mark.parametrize('client_fixture,account_fixture,role_label', [
    ('user_client', 'user', 'Utilisateur'), ('admin_client', 'admin', 'Administrateur'),
])
def test_roles_and_own_identity(request, client_fixture, account_fixture, role_label):
    client = request.getfixturevalue(client_fixture)
    account = request.getfixturevalue(account_fixture)
    response = client.get(PROFILE)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert account.username in html and account.email in html
    assert role_label in html and account.role in html
    assert account.created_at.strftime('%d/%m/%Y') in html
    assert 'MFA activé' in html and 'Compte actif' in html
    assert 'Argon2id' in html and '30 minutes' in html
    assert 'aria-current="page"' in html
    assert 'css/profile.css' in html


def test_query_cannot_select_another_account(user_client, user, admin):
    response = user_client.get(PROFILE, query_string={'user_id': admin.id, 'id': admin.id, 'role': 'ADMIN', 'email': admin.email})
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert user.email in html and admin.email not in html and admin.username not in html
    assert 'Administrateur' not in html


def test_no_sensitive_values_or_caching(app, user, clock):
    client = complete(app, user, clock)
    with client.session_transaction() as cookie:
        token = cookie[sessions.FULL_TOKEN_KEY]
    with app.app_context():
        account = db.session.get(User, user.id)
        row = AuthSession.query.filter_by(token_hash=sessions.hash_session_token(token)).one()
        sensitive = (PASSWORD, account.password_hash, account.mfa_secret_encrypted,
                     decrypt_secret(account.mfa_secret_encrypted), token, row.token_hash)
    response = client.get(PROFILE)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert all(value not in html for value in sensitive)
    assert 'no-store' in response.headers['Cache-Control']
    assert "style-src 'self'" in response.headers['Content-Security-Policy']
    assert ' style=' not in html and 'data-password-toggle' not in html


def test_authenticated_navigation(user_client):
    html = user_client.get('/').get_data(as_text=True)
    assert 'href="/auth/profile"' in html and 'Mon profil' in html
    assert 'href="/auth/login"' not in html
    assert 'href="/auth/register"' not in html


def test_profile_read_only(user_client, app, user):
    # Désactiver CSRF seulement dans ce test pour isoler le contrôle de méthode HTTP.
    app.config['WTF_CSRF_ENABLED'] = False
    for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        assert user_client.open(PROFILE, method=method, data={'role': 'ADMIN'}).status_code == 405
    with app.app_context():
        account = db.session.get(User, user.id)
        assert account.role == 'USER' and account.email == user.email


def test_profile_escapes_user_content(app, user):
    with app.app_context():
        account = db.session.get(User, user.id)
        account.username = '<script>alert(123)</script>'
        db.session.commit()
    client = app.test_client(user=user)
    html = client.get(PROFILE).get_data(as_text=True)
    assert '<script>alert(123)</script>' not in html
    assert '&lt;script&gt;alert(123)&lt;/script&gt;' in html


def test_exact_session_dates_and_expiration(app, user, clock):
    client = complete(app, user, clock)
    start = clock[0]
    html = client.get(PROFILE).get_data(as_text=True)
    assert start.isoformat() + 'Z' in html
    assert (start + timedelta(minutes=30)).isoformat() + 'Z' in html
    clock[0] += timedelta(minutes=30)
    assert_login_required(client.get(PROFILE))


def test_revoked_session_denied(app, user, clock):
    client = complete(app, user, clock)
    with app.app_context():
        sessions.revoke_user_sessions(user.id)
        db.session.commit()
    assert_login_required(client.get(PROFILE))


def test_disabled_account_denied(app, user, clock):
    client = complete(app, user, clock)
    with app.app_context():
        db.session.get(User, user.id).is_active = False
        db.session.commit()
    assert_login_required(client.get(PROFILE))


def test_mfa_disabled_account_denied(app, user, clock):
    client = complete(app, user, clock)
    with app.app_context():
        db.session.get(User, user.id).mfa_enabled = False
        db.session.commit()
    assert_login_required(client.get(PROFILE))


def test_missing_server_token_denied(app, user):
    client = app.test_client(user=user)
    with client.session_transaction() as cookie:
        cookie.pop(sessions.FULL_TOKEN_KEY)
    assert_login_required(client.get(PROFILE))


def test_profile_styles_local(client):
    response = client.get('/static/css/profile.css')
    assert response.status_code == 200
    assert b'.profile-shell' in response.data
