import base64
import re
from datetime import timedelta
from html import unescape
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from app.extensions import db
from app.models import AuthSession, User
from app.modules.auth.services import register_user
from app.modules.mfa import services
from app.security.auth_sessions import utc_now
from app.security.encryption import decrypt_secret

SETUP = "/mfa/setup"
LOGIN = "/auth/login"
PASSWORD = "SyntheticTestPassword123!"
EMAIL = "enrollment@example.com"


def csrf_token(client, path):
    page = client.get(path)
    assert page.status_code == 200
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.get_data(as_text=True))
    assert match is not None
    return match.group(1)


def login(client, email=EMAIL):
    return client.post(LOGIN, data={
        "email": email, "password": PASSWORD,
        "csrf_token": csrf_token(client, LOGIN),
    })


@pytest.fixture
def pending_account(app, client):
    with app.app_context():
        account_id = register_user("enrollment", EMAIL, PASSWORD).id
    result = login(client)
    assert result.status_code == 303 and result.location == SETUP
    return account_id


def prepare(client):
    token = csrf_token(client, SETUP)
    result = client.post(SETUP, data={"csrf_token": token})
    assert result.status_code == 303 and result.location == SETUP
    return token


def test_setup_get_does_not_generate_secret(app, client, pending_account):
    page = client.get(SETUP)
    assert page.status_code == 200
    assert "Générer mon QR code" in unescape(page.get_data(as_text=True))
    assert b"data:image/png;base64," not in page.data
    with app.app_context():
        assert db.session.get(User, pending_account).mfa_secret_encrypted is None


def test_setup_generates_encrypted_secret_and_qr(app, client, pending_account, monkeypatch):
    uris = []
    real_make = services.qrcode.make

    def capture(uri):
        uris.append(uri)
        return real_make(uri)

    monkeypatch.setattr(services.qrcode, "make", capture)
    prepare(client)
    page = client.get(SETUP)
    assert page.status_code == 200
    assert page.headers["Cache-Control"] == "no-store"
    assert "img-src 'self' data:" in page.headers["Content-Security-Policy"]
    with app.app_context():
        account = db.session.get(User, pending_account)
        encrypted = account.mfa_secret_encrypted
        secret = decrypt_secret(encrypted)
        assert re.fullmatch(r"[A-Z2-7]{32}", secret)
        assert encrypted != secret
        assert account.mfa_enabled is False
        assert account.mfa_last_used_step is None
        assert AuthSession.query.count() == 1
    assert len(uris) == 1
    uri = urlparse(uris[0])
    assert uri.scheme == "otpauth" and uri.netloc == "totp"
    params = parse_qs(uri.query)
    assert params["issuer"] == ["SécuLog"]
    assert params["secret"] == [secret]
    assert params.get("digits", ["6"]) == ["6"]
    assert params.get("period", ["30"]) == ["30"]
    assert EMAIL in unquote(uri.path)
    html = page.get_data(as_text=True)
    match = re.search(r'src="data:image/png;base64,([A-Za-z0-9+/=]+)"', html)
    assert match and base64.b64decode(match.group(1), validate=True).startswith(b"\x89PNG\r\n\x1a\n")
    assert secret in html  # saisie manuelle explicitement prévue
    assert encrypted not in html and uris[0] not in html
    assert secret not in str(page.headers)
    with client.session_transaction() as cookie:
        assert secret not in str(dict(cookie)) and encrypted not in str(dict(cookie))
        assert "_user_id" not in cookie
    assert client.get("/__test__/identity").json["authenticated"] is False


def test_setup_repeated_post_and_reload_preserve_secret(app, client, pending_account):
    token = prepare(client)
    with app.app_context():
        first = db.session.get(User, pending_account).mfa_secret_encrypted
    for _ in range(2):
        assert client.get(SETUP).status_code == 200
        assert client.post(SETUP, data={"csrf_token": token}).status_code == 303
    with app.app_context():
        assert db.session.get(User, pending_account).mfa_secret_encrypted == first


def test_setup_new_login_preserves_unactivated_secret(app, client, pending_account):
    prepare(client)
    with app.app_context():
        first = db.session.get(User, pending_account).mfa_secret_encrypted
    assert login(client).location == SETUP
    page = client.get(SETUP)
    assert page.status_code == 200 and b"data:image/png;base64," in page.data
    with app.app_context():
        assert db.session.get(User, pending_account).mfa_secret_encrypted == first


@pytest.mark.parametrize("token", [None, "forged-token"])
def test_setup_requires_valid_csrf(app, client, pending_account, token):
    csrf_token(client, SETUP)
    data = {} if token is None else {"csrf_token": token}
    assert client.post(SETUP, data=data).status_code == 400
    with app.app_context():
        assert db.session.get(User, pending_account).mfa_secret_encrypted is None


def test_anonymous_cannot_generate_qr(app, client):
    with app.app_context():
        account_id = register_user("enrollment", EMAIL, PASSWORD).id
    token = csrf_token(client, LOGIN)
    assert client.get(SETUP).location == LOGIN
    assert client.post(SETUP, data={"csrf_token": token}).location == LOGIN
    with app.app_context():
        assert db.session.get(User, account_id).mfa_secret_encrypted is None


@pytest.mark.parametrize("status", ["expired", "revoked", "disabled"])
def test_invalid_pending_cannot_read_prepared_secret(app, client, pending_account, status):
    prepare(client)
    with app.app_context():
        account = db.session.get(User, pending_account)
        secret = decrypt_secret(account.mfa_secret_encrypted)
        row = AuthSession.query.one()
        if status == "expired":
            row.created_at = utc_now() - timedelta(minutes=6)
            row.expires_at = row.created_at + timedelta(minutes=5)
        elif status == "revoked":
            row.revoked_at = utc_now()
        else:
            account.is_active = False
        db.session.commit()
    page = client.get(SETUP)
    assert page.status_code == 303 and page.location == LOGIN
    assert secret not in page.get_data(as_text=True)
    assert b"data:image/png;base64," not in page.data


def test_enrolled_account_cannot_regenerate_secret(app, client, user):
    with app.app_context():
        first = db.session.get(User, user.id).mfa_secret_encrypted
    assert login(client, user.email).location == "/mfa/verify"
    token = csrf_token(client, LOGIN)
    assert client.get(SETUP).location == "/mfa/verify"
    assert client.post(SETUP, data={"csrf_token": token}).location == "/mfa/verify"
    assert b"data:image/png;base64," not in client.get("/mfa/verify").data
    with app.app_context():
        assert db.session.get(User, user.id).mfa_secret_encrypted == first


def test_setup_corrupted_secret_fails_closed(app, client, pending_account):
    with app.app_context():
        account = db.session.get(User, pending_account)
        account.mfa_secret_encrypted = "invalid-encrypted-value"
        db.session.commit()
    result = client.get(SETUP)
    assert result.status_code == 500
    assert b"invalid-encrypted-value" not in result.data
    with app.app_context():
        account = db.session.get(User, pending_account)
        assert account.mfa_secret_encrypted == "invalid-encrypted-value"
        assert not account.mfa_enabled


def test_setup_post_rate_limit(client, pending_account):
    token = csrf_token(client, SETUP)
    for _ in range(5):
        assert client.post(SETUP, data={"csrf_token": token}).status_code == 303
    assert client.post(SETUP, data={"csrf_token": token}).status_code == 429
    assert client.get(SETUP).status_code == 200