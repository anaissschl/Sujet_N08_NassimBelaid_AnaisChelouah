"""Quotas transversaux : vraies requêtes HTTP et sessions partielles serveur."""
import re

from app.models import AuthSession
from app.security.auth_sessions import TOKEN_KEY, hash_session_token

LOGIN = '/auth/login'
SETUP = '/mfa/setup'
VERIFY = '/mfa/verify'
LOGOUT = '/auth/logout'
PASSWORD = 'SyntheticTestPassword123!'


def csrf(client, path, ip='127.0.0.1'):
    response = client.get(path, environ_overrides={'REMOTE_ADDR': ip})
    assert response.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"',
                      response.get_data(as_text=True))
    assert match
    return match.group(1)


def login(client, email, ip='127.0.0.1', password=PASSWORD):
    return client.post(LOGIN, data={'email': email, 'password': password,
                                    'csrf_token': csrf(client, LOGIN, ip)},
                       environ_overrides={'REMOTE_ADDR': ip})


def pending(client, account, ip='127.0.0.1'):
    response = login(client, account.email, ip)
    assert (response.status_code, response.location) == (303, VERIFY)
    return csrf(client, VERIFY, ip)


def post_mfa(client, path, token, ip='127.0.0.1', **extra):
    return client.post(path, data={'csrf_token': token, 'code': 'nototp', **extra},
                       environ_overrides={'REMOTE_ADDR': ip})


def test_shared_mfa_ip_quota(client, user):
    token = pending(client, user)
    for path in (VERIFY, SETUP, VERIFY, SETUP, VERIFY):
        assert post_mfa(client, path, token).status_code == (400 if path == VERIFY else 303)
    response = post_mfa(client, SETUP, token)
    assert response.status_code == 429
    assert post_mfa(client, VERIFY, token).status_code == 429
    assert client.get('/__test__/identity').json['authenticated'] is False


def test_shared_mfa_account_quota_survives_new_pending(app, client, user):
    token = pending(client, user)
    for i in range(5):
        assert post_mfa(client, SETUP, token, f'192.0.2.{i+1}').status_code == 303
    # Un autre navigateur et une nouvelle session ne remettent pas le quota à zéro.
    second = app.test_client()
    token = pending(second, user, '192.0.2.50')
    for i in range(5):
        assert post_mfa(second, VERIFY, token, f'192.0.2.{i+10}').status_code == 400
    assert post_mfa(second, VERIFY, token, '192.0.2.99').status_code == 429
    assert second.get('/__test__/identity').json['authenticated'] is False


def test_revoked_pending_cookie_does_not_charge_account(app, client, user):
    token = pending(client, user)
    name = app.config['SESSION_COOKIE_NAME']
    old_cookie = client.get_cookie(name).value
    with client.session_transaction() as data:
        old_hash = hash_session_token(data[TOKEN_KEY])
    # Une nouvelle connexion du même navigateur révoque la précédente.
    live_token = pending(client, user)
    with app.app_context():
        assert AuthSession.query.filter_by(token_hash=old_hash).one().revoked_at is not None
    stale = app.test_client()
    for i in range(10):
        stale.set_cookie(name, old_cookie)
        result = post_mfa(stale, VERIFY, token, f'198.51.100.{i+1}')
        assert (result.status_code, result.location) == (303, LOGIN)
    assert post_mfa(client, VERIFY, live_token, '192.0.2.90').status_code == 400


def test_mfa_quota_isolated_between_accounts(app, client, user, make_user):
    token = pending(client, user)
    for i in range(10):
        assert post_mfa(client, VERIFY, token, f'192.0.2.{i+1}').status_code == 400
    assert post_mfa(client, VERIFY, token, '192.0.2.50').status_code == 429
    other = app.test_client()
    token = pending(other, make_user('other_rate_account'), '192.0.2.60')
    assert post_mfa(other, VERIFY, token, '192.0.2.60').status_code == 400


def test_mfa_get_does_not_consume_shared_quota(client, user):
    token = pending(client, user)
    for _ in range(12):
        assert client.get(VERIFY).status_code == 200
        assert client.get(SETUP).status_code == 303
    for _ in range(5):
        assert post_mfa(client, VERIFY, token).status_code == 400
    assert post_mfa(client, VERIFY, token).status_code == 429


def test_429_headers_and_logout_still_available(client, user):
    token = pending(client, user)
    for _ in range(5):
        assert post_mfa(client, VERIFY, token).status_code == 400
    response = post_mfa(client, VERIFY, token)
    assert response.status_code == 429
    assert int(response.headers['Retry-After']) >= 0
    assert response.headers['X-RateLimit-Limit'] == '5'
    assert response.headers['Cache-Control'] == 'no-store'
    assert 'Trop de tentatives' in response.get_data(as_text=True)
    assert 'nototp' not in response.get_data(as_text=True)
    assert client.post(LOGOUT, data={'csrf_token': token}).status_code == 303
    assert client.get(VERIFY).location == LOGIN


def test_login_and_mfa_have_separate_ip_budgets(client, user):
    for i in range(4):
        assert login(client, f'unknown{i}@example.com').status_code == 401
    token = pending(client, user)
    assert post_mfa(client, VERIFY, token).status_code == 400


def test_rate_limit_configuration_is_fail_closed(app):
    assert app.config['RATELIMIT_STRATEGY'] == 'fixed-window'
    assert app.config['RATELIMIT_SWALLOW_ERRORS'] is False
    assert app.config['RATELIMIT_IN_MEMORY_FALLBACK_ENABLED'] is False
    assert app.config['RATELIMIT_RETRY_AFTER'] == 'delta-seconds'
    assert app.config['RATELIMIT_HEADERS_ENABLED'] is True
