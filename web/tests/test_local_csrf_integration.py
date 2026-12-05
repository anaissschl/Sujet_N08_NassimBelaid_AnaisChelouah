"""Contrat HTTP local et HTTPS futur, sans serveur ni certificat TLS."""
import re
from datetime import timedelta, timezone

import pyotp
import pytest
from cryptography.fernet import Fernet

from app import create_app
from app.extensions import db
from app.models import User
from app.modules.auth.services import register_user
from app.modules.mfa import services as mfa_services
from app.security import auth_sessions as sessions
from app.security.encryption import decrypt_secret

REGISTER = "/auth/register"
LOGIN = "/auth/login"
SETUP = "/mfa/setup"
VERIFY = "/mfa/verify"
PROFILE = "/auth/profile"
LOGOUT = "/auth/logout"
EVALUATION = "/evaluation/"
PASSWORD = "SyntheticLocalPassword123!"
EVALUATED = "Synthetic-Local-Evaluation-42!"


@pytest.fixture(params=["http://127.0.0.1:5001", "https://localhost"], ids=["local-http", "deployment-https"])
def local_env(tmp_path, monkeypatch, request):
    origin = request.param
    secure = origin.startswith("https:")
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "synthetic-local-csrf-only",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'local.sqlite3').as_posix()}",
        "SESSION_COOKIE_SECURE": secure,
        "RATELIMIT_STORAGE_URI": "memory://",
        "SECULOG_ENV": "test",
    })
    # Ne jamais activer artificiellement la protection dans la fixture :
    # les assertions vérifient les réglages réels de l'application.
    assert app.config["WTF_CSRF_ENABLED"] is True
    assert app.config["WTF_CSRF_SSL_STRICT"] is True
    now = sessions.utc_now()
    clock = [now.replace(second=now.second // 30 * 30 + 5, microsecond=0)]
    monkeypatch.setattr(sessions, "utc_now", lambda: clock[0])
    monkeypatch.setattr(mfa_services, "utc_now", lambda: clock[0])
    with app.app_context():
        db.create_all()
    yield app, clock, origin
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def assert_headers(response, origin):
    secure = origin.startswith("https:")
    assert response.headers["Referrer-Policy"] == ("same-origin" if secure else "no-referrer")
    assert response.headers["Cache-Control"] == "no-store"
    if secure:
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
    else:
        assert "Strict-Transport-Security" not in response.headers
    assert "form-action 'self'" in response.headers["Content-Security-Policy"]


def get(client, path, origin):
    response = client.get(path, base_url=origin)
    assert_headers(response, origin)
    return response


def snapshot(app):
    with app.app_context(), db.engine.connect() as connection:
        return tuple(connection.connection.driver_connection.iterdump())


def submit(app, client, page, path, fields, status, location=None, *, origin):
    """Refuser les jetons invalides et, en HTTPS, les référents incorrects."""
    secure = origin.startswith("https:")
    response = get(client, page, origin)
    assert response.status_code == 200
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', response.get_data(as_text=True))
    assert token is not None
    cookie = client.get_cookie(app.config["SESSION_COOKIE_NAME"], domain="localhost" if secure else "127.0.0.1")
    assert cookie is not None
    assert cookie.secure == secure and cookie.http_only and cookie.same_site == "Lax"
    payload = {**fields, "csrf_token": token.group(1)}
    # Jeton valide, mais issu d'une autre session navigateur.
    other = app.test_client()
    other_page = get(other, REGISTER, origin)
    other_token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', other_page.get_data(as_text=True))
    assert other_page.status_code == 200 and other_token is not None
    before = snapshot(app)
    legitimate_headers = {"Referer": origin + page} if secure else {}
    rejected = [
        (fields, legitimate_headers),
        ({**payload, "csrf_token": "invalid-token"}, legitimate_headers),
        ({**payload, "csrf_token": other_token.group(1)}, legitimate_headers),
    ]
    if secure:
        rejected.extend((payload, headers) for headers in (
            {}, {"Referer": "https://foreign.example/"},
            {"Referer": "https://localhost:8443/"},
            {"Referer": "http://localhost/"},
        ))
    for data, headers in rejected:
        refused = client.post(path, base_url=origin, data=data, headers=headers)
        assert refused.status_code == 400, (path, refused.status_code)
        assert "Location" not in refused.headers
        assert_headers(refused, origin)
        assert PASSWORD not in refused.get_data(as_text=True)
        assert EVALUATED not in refused.get_data(as_text=True)
        assert snapshot(app) == before
    # HTTP local : aucun Referer exigé. HTTPS : Referer de même origine obligatoire.
    accepted = client.post(path, base_url=origin, data=payload, headers=legitimate_headers)
    assert accepted.status_code == status, (path, accepted.status_code)
    if location is not None:
        assert accepted.location == location
    assert_headers(accepted, origin)
    return accepted


def code(secret, clock):
    return pyotp.TOTP(secret).at(int(clock[0].replace(tzinfo=timezone.utc).timestamp()))


def test_user_forms_csrf_in_both_modes(local_env, fake_ai_service):
    app, clock, origin = local_env
    client = app.test_client()
    email = "local_user@example.com"
    submit(app, client, REGISTER, REGISTER, {
        "username": "local_user", "email": email,
        "password": PASSWORD, "confirm_password": PASSWORD,
    }, 303, LOGIN, origin=origin)
    submit(app, client, LOGIN, LOGIN, {"email": email, "password": PASSWORD}, 303, SETUP, origin=origin)
    submit(app, client, SETUP, SETUP, {"action": "generate"}, 303, SETUP, origin=origin)
    with app.app_context():
        secret = decrypt_secret(User.query.filter_by(email=email).one().mfa_secret_encrypted)
    submit(app, client, SETUP, SETUP, {"action": "activate", "code": code(secret, clock)}, 303, "/", origin=origin)
    assert get(client, PROFILE, origin).status_code == 200

    # Le service ne doit être appelé que lors de la soumission légitime.
    before = snapshot(app)
    response = submit(app, client, EVALUATION, EVALUATION, {"password": EVALUATED}, 200, origin=origin)
    fake_ai_service.assert_called_once_with(EVALUATED)
    assert 'class="strength-label strength-medium">Moyen<' in response.get_data(as_text=True)
    assert EVALUATED not in response.get_data(as_text=True)
    assert snapshot(app) == before
    submit(app, client, PROFILE, LOGOUT, {}, 303, LOGIN, origin=origin)
    assert get(client, PROFILE, origin).location == LOGIN

    clock[0] += timedelta(seconds=30)
    submit(app, client, LOGIN, LOGIN, {"email": email, "password": PASSWORD}, 303, VERIFY, origin=origin)
    submit(app, client, VERIFY, VERIFY, {"code": code(secret, clock)}, 303, "/", origin=origin)
    assert get(client, PROFILE, origin).status_code == 200


def test_admin_status_csrf_in_both_modes(local_env):
    app, clock, origin = local_env
    # L'ADMIN est créé par la commande officielle, sans promotion directe.
    result = app.test_cli_runner().invoke(args=["create-admin"], input=(
        f"local_admin\nlocal_admin@example.com\n{PASSWORD}\n{PASSWORD}\n"
    ))
    assert result.exit_code == 0, result.output
    assert PASSWORD not in result.output
    with app.app_context():
        target = register_user("local_target", "local_target@example.com", PASSWORD)
        target_id = target.id
    client = app.test_client()
    submit(app, client, LOGIN, LOGIN, {
        "email": "local_admin@example.com", "password": PASSWORD,
    }, 303, SETUP, origin=origin)
    submit(app, client, SETUP, SETUP, {"action": "generate"}, 303, SETUP, origin=origin)
    with app.app_context():
        secret = decrypt_secret(User.query.filter_by(username="local_admin").one().mfa_secret_encrypted)
    submit(app, client, SETUP, SETUP, {"action": "activate", "code": code(secret, clock)}, 303, "/", origin=origin)
    assert get(client, "/admin/", origin).status_code == 200
    path = f"/admin/users/{target_id}/status"
    for active, expected_epoch in ((False, 1), (True, 2)):
        value = "1" if active else "0"
        result = submit(app, client, path + "/confirm?is_active=" + value, path,
                        {"is_active": value}, 303, origin=origin)
        assert result.location.split("?", 1)[0] == "/admin/"
        with app.app_context():
            target = db.session.get(User, target_id)
            assert target.is_active is active
            assert target.auth_epoch == expected_epoch
    submit(app, client, PROFILE, LOGOUT, {}, 303, LOGIN, origin=origin)
    assert get(client, "/admin/", origin).location == LOGIN


def test_complete_workflow_with_provisioned_admin(local_env, ai_reference_cases):
    """Vrai parcours CLI + inscription publique + MFA + RBAC + révocation."""
    app, clock, origin = local_env
    user_email = "complete_user@example.com"
    admin_email = "complete_admin@example.com"
    user_client, admin_client = app.test_client(), app.test_client()
    cookie_name = app.config["SESSION_COOKIE_NAME"]
    domain = "localhost" if origin.startswith("https:") else "127.0.0.1"

    def post(client, page, path, fields, expected):
        response = get(client, page, origin)
        assert response.status_code == 200
        match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', response.get_data(as_text=True))
        assert match is not None
        result = client.post(path, base_url=origin, data={**fields, "csrf_token": match.group(1)},
                             headers={"Referer": origin + page} if origin.startswith("https:") else {})
        assert result.status_code == expected, (path, result.status_code)
        return result

    def enroll(client, email):
        assert post(client, LOGIN, LOGIN, {"email": email, "password": PASSWORD}, 303).location == SETUP
        assert get(client, EVALUATION, origin).status_code == 401
        assert get(client, "/admin/", origin).status_code == 401
        assert get(client, PROFILE, origin).status_code == 401
        assert post(client, SETUP, SETUP, {"action": "generate"}, 303).location == SETUP
        with app.app_context():
            account = User.query.filter_by(email=email).one()
            secret, user_id = decrypt_secret(account.mfa_secret_encrypted), account.id
        assert post(client, SETUP, SETUP, {"action": "activate", "code": code(secret, clock)}, 303).location == "/"
        assert get(client, PROFILE, origin).status_code == 200
        return user_id, secret

    result = app.test_cli_runner().invoke(args=["create-admin"], input=(
        f"complete_admin\n{admin_email}\n{PASSWORD}\n{PASSWORD}\n"
    ))
    assert result.exit_code == 0 and PASSWORD not in result.output
    assert post(user_client, REGISTER, REGISTER, {"username": "complete_user", "email": user_email,
                "password": PASSWORD, "confirm_password": PASSWORD, "role": "ADMIN"}, 303).location == LOGIN
    user_id, user_secret = enroll(user_client, user_email)
    admin_id, _ = enroll(admin_client, admin_email)
    with app.app_context():
        assert db.session.get(User, user_id).role == "USER"
        assert db.session.get(User, admin_id).role == "ADMIN"
    assert get(user_client, "/admin/", origin).status_code == 403
    path = f"/admin/users/{user_id}/status"
    unchanged = snapshot(app)
    post(user_client, PROFILE, path, {"is_active": "0"}, 403)
    assert snapshot(app) == unchanged
    admin_page = get(admin_client, "/admin/", origin)
    assert admin_page.status_code == 200
    assert user_email in admin_page.get_data(as_text=True)
    assert f'id="account-action-{admin_id}"' not in admin_page.get_data(as_text=True)
    # Vérifier les trois classes avec les véritables références IA.
    display = {
        0: ("weak", "Faible"),
        1: ("medium", "Moyen"),
        2: ("strong", "Fort"),
    }
    reference_ids = ("repetitions", "mixed_digits", "mixed_long")
    references = {case["id"]: case for case in ai_reference_cases}
    assert {references[ref]["expected"]["classe"] for ref in reference_ids} == {0, 1, 2}

    for reference_id in reference_ids:
        case = references[reference_id]
        password = case["password"]
        strength, label = display[case["expected"]["classe"]]
        before = snapshot(app)
        response = post(user_client, EVALUATION, EVALUATION, {"password": password}, 200)
        html = response.get_data(as_text=True)
        assert f'class="strength-label strength-{strength}">{label}<' in html
        assert password not in html
        assert snapshot(app) == before
    assert post(admin_client, EVALUATION, EVALUATION, {"password": EVALUATED}, 200).status_code == 200
    old_cookie = user_client.get_cookie(cookie_name, domain=domain).value
    for active, epoch in ((False, 1), (True, 2)):
        value = "1" if active else "0"
        post(admin_client, path + "/confirm?is_active=" + value, path, {"is_active": value}, 303)
        with app.app_context():
            target = db.session.get(User, user_id)
            assert target.is_active is active and target.auth_epoch == epoch
        replay = app.test_client()
        replay.set_cookie(cookie_name, old_cookie, domain=domain)
        assert get(replay, EVALUATION, origin).location == LOGIN
    assert get(user_client, PROFILE, origin).location == LOGIN
    clock[0] += timedelta(seconds=30)
    assert post(user_client, LOGIN, LOGIN, {"email": user_email, "password": PASSWORD}, 303).location == VERIFY
    assert post(user_client, VERIFY, VERIFY, {"code": code(user_secret, clock)}, 303).location == "/"
    assert get(user_client, EVALUATION, origin).status_code == 200
    for client, private_path in ((user_client, PROFILE), (admin_client, "/admin/")):
        assert post(client, PROFILE, LOGOUT, {}, 303).location == LOGIN
        assert get(client, private_path, origin).location == LOGIN
