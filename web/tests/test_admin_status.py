import builtins
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import pytest
from flask import session
from flask_wtf.csrf import generate_csrf
from sqlalchemy import event

from app.extensions import db
from app.models import Role, User
from app.modules.admin import services


def status_url(user_id):
    return f"/admin/users/{user_id}/status"


def csrf_token(app, client):
    with app.test_request_context():
        token = generate_csrf()
        seed = session["csrf_token"]
    with client.session_transaction() as state:
        state["csrf_token"] = seed
    return token


def stored_active(app, user_id):
    with app.app_context():
        return db.session.get(User, user_id).is_active


class StatusFormParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.fields = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input" and attrs.get("type") == "hidden":
            self.fields[attrs["name"]] = attrs["value"]


@pytest.fixture
def revocations(monkeypatch):
    calls = []

    def revoke(user_id):
        assert db.session.get(User, user_id).is_active is False
        calls.append(user_id)

    monkeypatch.setattr(services, "_load_session_revoker", lambda: revoke)
    return calls


@pytest.mark.parametrize("identity, expected", [
    ("visitor", 401), ("user", 403), ("pending_admin", 401), ("disabled_admin", 401),
])
def test_rbac_refuses_status_change(app, make_user, user, admin, revocations, identity, expected):
    actor = {
        "visitor": None, "user": user, "pending_admin": admin, "disabled_admin": None,
    }[identity]
    if identity == "disabled_admin":
        actor = make_user("disabled_admin", role=Role.ADMIN, active=False)
    client = app.test_client(user=actor)
    if identity == "pending_admin":
        with client.session_transaction() as state:
            state["pending_user_id"] = admin.id
            state["pending_auth_at"] = 1_700_000_000

    token = csrf_token(app, client)
    confirmation = client.get(status_url(user.id) + "/confirm?is_active=0")
    assert confirmation.status_code == (302 if expected == 401 else expected)
    if expected == 401:
        assert confirmation.headers["Location"] == "/auth/login"
    response = client.post(status_url(user.id), data={"csrf_token": token, "is_active": "0"})
    assert response.status_code == expected
    assert stored_active(app, user.id) and not revocations


@pytest.mark.parametrize("invalid_fields", [
    {}, {"is_active": ""}, {"is_active": "false"}, {"is_active": "2"},
    {"is_active": ["0", "1"]}, {"is_active": ["1", "1"]},
])
def test_invalid_status_fields_are_refused(app, admin_client, user, revocations, invalid_fields):
    data = {"csrf_token": csrf_token(app, admin_client), **invalid_fields}
    assert admin_client.post(status_url(user.id), data=data).status_code == 400
    assert stored_active(app, user.id) and not revocations


@pytest.mark.parametrize("token_kind", ["missing", "invalid"])
def test_csrf_is_required(app, admin_client, user, revocations, token_kind):
    csrf_token(app, admin_client)
    data = {"is_active": "0"}
    if token_kind == "invalid":
        data["csrf_token"] = "invalid"
    assert admin_client.post(status_url(user.id), data=data).status_code == 400
    assert stored_active(app, user.id) and not revocations


@pytest.mark.parametrize("target, expected", [
    ("self", 403), ("other_admin", 403), ("missing", 404), ("zero", 400), ("overflow", 400),
])
def test_target_constraints(app, admin_client, admin, make_user, revocations, target, expected):
    other_admin = make_user("other_admin", role=Role.ADMIN)
    target_id = {
        "self": admin.id, "other_admin": other_admin.id, "missing": 987654,
        "zero": 0, "overflow": 2**63,
    }[target]
    data = {"csrf_token": csrf_token(app, admin_client), "is_active": "0"}
    assert admin_client.post(status_url(target_id), data=data).status_code == expected
    assert stored_active(app, admin.id) and stored_active(app, other_admin.id)
    assert not revocations


@pytest.mark.parametrize("path, expected", [
    ("?status=unknown", 400), ("?page=0", 400), ("?q=" + "a" * 101, 400),
])
def test_redirect_criteria_are_validated_before_writing(app, admin_client, user, revocations, path, expected):
    data = {"csrf_token": csrf_token(app, admin_client), "is_active": "0"}
    assert admin_client.post(status_url(user.id) + path, data=data).status_code == expected
    assert stored_active(app, user.id) and not revocations


def test_read_only_confirmation_and_prg(app, admin_client, admin, user, make_user, revocations):
    other = make_user("other")
    path = status_url(user.id)
    criteria = "?q=test_user&status=active&page=1"
    listing = admin_client.get("/admin/" + criteria)
    assert f'id="account-action-{user.id}"' in listing.get_data(as_text=True)
    assert admin_client.get(path).status_code == 405
    confirm = admin_client.get(path + "/confirm" + criteria + "&is_active=0")
    html = confirm.get_data(as_text=True)
    assert confirm.status_code == 200
    assert 'aria-labelledby="status-heading"' in html and user.username in html
    assert "Toutes ses sessions en cours seront révoquées." in html
    assert f"#account-action-{user.id}" in html
    assert stored_active(app, user.id) and not revocations
    fields = StatusFormParser(html).fields
    assert set(fields) == {"csrf_token", "is_active"} and fields["is_active"] == "0"

    response = admin_client.post(path + criteria + "&next=https://external.invalid/", data={
        **fields, "user_id": other.id, "next": "https://external.invalid/",
    })
    assert response.status_code == 303
    location = urlsplit(response.headers["Location"])
    assert not location.scheme and not location.netloc and location.path == "/admin/"
    assert parse_qs(location.query) == {"q": ["test_user"], "status": ["active"], "page": ["1"]}
    html = admin_client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Le compte utilisateur a été désactivé." in html
    assert "Aucun compte ne correspond à votre recherche." in html
    assert "<dd>2</dd>" in html and html.count("<dd>1</dd>") == 2
    assert revocations == [user.id] and stored_active(app, other.id)
    assert stored_active(app, admin.id)
    with app.app_context():
        updated = db.session.get(User, user.id)
        assert updated.is_active is False
        for name in ("role", "username", "email", "password_hash", "mfa_enabled",
                     "mfa_secret_encrypted", "mfa_last_used_step", "created_at"):
            assert getattr(updated, name) == getattr(user, name)


def test_reactivation_and_repeated_submissions(app, admin_client, user, revocations):
    path = status_url(user.id)
    token = csrf_token(app, admin_client)
    for expected in ("Le compte utilisateur a été désactivé.", "Le compte est déjà désactivé."):
        response = admin_client.post(path, data={"csrf_token": token, "is_active": "0"}, follow_redirects=True)
        assert expected in response.get_data(as_text=True)
    assert stored_active(app, user.id) is False
    assert revocations == [user.id]

    confirm = admin_client.get(path + "/confirm?is_active=1").get_data(as_text=True)
    assert "Une nouvelle authentification sera nécessaire." in confirm
    fields = StatusFormParser(confirm).fields
    assert fields["is_active"] == "1"
    for expected in ("Le compte utilisateur a été réactivé.", "Le compte est déjà actif."):
        response = admin_client.post(path, data=fields, follow_redirects=True)
        assert expected in response.get_data(as_text=True)
    assert stored_active(app, user.id)
    assert revocations == [user.id]


def test_revocation_precedes_the_only_commit(app, admin_client, user, monkeypatch):
    calls = []

    def revoke(user_id):
        assert user_id == user.id and db.session.get(User, user_id).is_active is False
        calls.append("revoke")

    monkeypatch.setattr(services, "_load_session_revoker", lambda: revoke)
    with app.app_context():
        engine = db.engine

    def commit(connection):
        calls.append("commit")

    event.listen(engine, "commit", commit)
    try:
        data = {"csrf_token": csrf_token(app, admin_client), "is_active": "0"}
        assert admin_client.post(status_url(user.id), data=data).status_code == 303
    finally:
        event.remove(engine, "commit", commit)
    assert calls == ["revoke", "commit"]
    assert stored_active(app, user.id) is False


@pytest.mark.parametrize("failure_stage", ["revocation", "commit"])
def test_status_rolls_back_on_failure(app, admin_client, user, monkeypatch, failure_stage):
    failure = "Synthetic-Private-Backend-Detail"
    calls = []

    def revoke(user_id):
        assert user_id == user.id and db.session.get(User, user_id).is_active is False
        calls.append("revoke")
        if failure_stage == "revocation":
            raise ValueError(failure)

    def fail_before_commit(sql_session):
        assert sql_session.get(User, user.id).is_active is False
        calls.append("commit")
        raise RuntimeError(failure)

    monkeypatch.setattr(services, "_load_session_revoker", lambda: revoke)
    with app.app_context():
        session_class = type(db.session())
    if failure_stage == "commit":
        event.listen(session_class, "before_commit", fail_before_commit)
    try:
        data = {"csrf_token": csrf_token(app, admin_client), "is_active": "0"}
        response = admin_client.post(status_url(user.id), data=data)
    finally:
        if failure_stage == "commit":
            event.remove(session_class, "before_commit", fail_before_commit)

    html = response.get_data(as_text=True)
    assert response.status_code == 500 and response.headers["Cache-Control"] == "no-store"
    assert failure not in html and "Le compte utilisateur a été désactivé." not in html
    assert stored_active(app, user.id)
    assert calls == (["revoke"] if failure_stage == "revocation" else ["revoke", "commit"])


def simulate_admin_revoker_import_failure(monkeypatch, missing_name, message):
    """Exercise the real import guard without breaking Flask-Login or MFA."""
    original_import = builtins.__import__

    def scoped_import(name, globals=None, locals=None, fromlist=(), level=0):
        if (globals is services.__dict__ and name == "security.auth_sessions"
                and level == 3 and "revoke_user_sessions" in fromlist):
            raise ModuleNotFoundError(message, name=missing_name)
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", scoped_import)


def test_absent_sessions_module_blocks_mutations(app, admin_client, user, make_user, monkeypatch):
    inactive = make_user("inactive", active=False)
    simulate_admin_revoker_import_failure(monkeypatch, "app.security.auth_sessions", "Synthetic missing revoker")
    listing = admin_client.get("/admin/")
    assert listing.status_code == 200
    html = listing.get_data(as_text=True)
    assert "La modification du statut est momentanément indisponible." in html
    assert "/status/confirm" not in html
    token = csrf_token(app, admin_client)
    for account, target in ((user, "0"), (inactive, "1")):
        path = status_url(account.id)
        assert admin_client.get(path + "/confirm?is_active=" + target).status_code == 503
        response = admin_client.post(path, data={"csrf_token": token, "is_active": target})
        assert response.status_code == 503
        assert "momentanément indisponible" in response.get_data(as_text=True)
        assert stored_active(app, account.id) == account.is_active


def test_internal_import_error_is_not_treated_as_missing_module(app, admin_client, user, monkeypatch):
    simulate_admin_revoker_import_failure(monkeypatch, "synthetic_missing_dependency", "Synthetic-Import-Detail")
    data = {"csrf_token": csrf_token(app, admin_client), "is_active": "0"}
    response = admin_client.post(status_url(user.id), data=data)
    assert response.status_code == 500
    assert "Synthetic-Import-Detail" not in response.get_data(as_text=True)
    assert stored_active(app, user.id)
