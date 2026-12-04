from inspect import unwrap
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask_login import login_user
from flask_wtf.csrf import generate_csrf

from app.security.auth_sessions import TOKEN_KEY

from app.extensions import db
from app.models import Role, User
from app.security.permissions import admin_required, authenticated_required


@pytest.fixture
def protected_view_calls():
    return Mock(return_value={"access": "granted"})


@pytest.fixture
def protected_url(app, protected_view_calls):
    url = "/__test__/protected"

    @app.get(url)
    @authenticated_required
    def protected_route():
        return protected_view_calls()

    return url


@pytest.fixture
def admin_view_calls():
    return Mock(return_value={"access": "admin_granted"})


@pytest.fixture
def admin_url(app, admin_view_calls):
    url = "/__test__/admin"

    @app.get(url)
    @admin_required
    def protected_admin_route():
        return admin_view_calls()

    return url


@pytest.fixture(params=[
    pytest.param(("protected_url", "protected_view_calls", Role.USER), id="private"),
    pytest.param(("admin_url", "admin_view_calls", Role.ADMIN), id="admin"),
])
def protected_endpoint(request):
    url_fixture, calls_fixture, role = request.param
    url = request.getfixturevalue(url_fixture)
    view_calls = request.getfixturevalue(calls_fixture)
    return url, view_calls, role


@pytest.fixture
def admin_post_urls(app, admin_view_calls):
    token_url = "/__test__/csrf-token"
    post_url = "/__test__/admin-action"

    @app.get(token_url)
    def csrf_token():
        return {"csrf_token": generate_csrf()}

    @app.post(post_url)
    @admin_required
    def protected_admin_action():
        return admin_view_calls()

    return token_url, post_url


@pytest.fixture(params=[
    pytest.param({"pending_user_id": 1}, id="pending_user_id"),
    pytest.param({"pending_auth_at": 1_700_000_000}, id="pending_auth_at"),
    pytest.param({TOKEN_KEY: "invalid-token"}, id="pending_token_only"),
    pytest.param(
        {"pending_user_id": 1, "pending_auth_at": 1_700_000_000},
        id="both_pending_keys",
    ),
])
def pending_mfa_session(request):
    return request.param


def assert_login_redirect(response):
    assert response.status_code == 302
    assert response.headers["Location"] == "/auth/login"
    assert response.headers["Cache-Control"] == "no-store"


def test_anonymous_access_is_denied(client, protected_url):
    assert_login_redirect(client.get(protected_url))


def test_authenticated_user_can_access(user_client, protected_url):
    response = user_client.get(protected_url)

    assert response.status_code == 200
    assert response.json == {"access": "granted"}


def test_authenticated_admin_can_access(admin_client, protected_url):
    response = admin_client.get(protected_url)

    assert response.status_code == 200
    assert response.json == {"access": "granted"}


def test_pending_mfa_is_denied(
    client, protected_url, protected_view_calls, pending_mfa_session
):
    with client.session_transaction() as session:
        session.update(pending_mfa_session)

    assert client.get(protected_url).status_code == 401
    protected_view_calls.assert_not_called()


def test_authenticated_identity_with_pending_mfa_is_denied(
    user_client, protected_url, protected_view_calls, pending_mfa_session
):
    with user_client.session_transaction() as session:
        session.update(pending_mfa_session)

    assert_login_redirect(user_client.get(protected_url))
    protected_view_calls.assert_not_called()


def test_disabled_account_is_denied(app, make_user, protected_url, protected_view_calls):
    user = make_user("disabled_rbac_user", active=False)
    client = app.test_client(user=user)

    assert_login_redirect(client.get(protected_url))
    protected_view_calls.assert_not_called()


def test_unknown_role_is_forbidden(client, protected_url, protected_view_calls, monkeypatch):
    identity = SimpleNamespace(
        is_authenticated=True,
        is_active=True,
        role="UNKNOWN",
    )
    monkeypatch.setattr("app.security.permissions.current_user", identity)

    assert client.get(protected_url).status_code == 403
    protected_view_calls.assert_not_called()


def test_denied_access_does_not_execute_view(
    client, protected_url, protected_view_calls
):
    assert_login_redirect(client.get(protected_url))
    protected_view_calls.assert_not_called()


def test_decorator_forwards_view_arguments(app, user):
    @authenticated_required
    def view(first, *, second):
        return first, second

    with app.test_request_context():
        assert login_user(user)
        assert view("positional", second="keyword") == ("positional", "keyword")


def test_decorator_preserves_view_name():
    @authenticated_required
    def protected_view():
        return None

    assert protected_view.__name__ == "protected_view"


@pytest.mark.parametrize("client_fixture, expected_status", [
    ("client", 302),
    ("user_client", 403),
    ("admin_client", 200),
])
def test_admin_access_by_role(
    request, client_fixture, expected_status, admin_url, admin_view_calls
):
    client = request.getfixturevalue(client_fixture)
    response = client.get(admin_url)

    assert response.status_code == expected_status
    if expected_status == 200:
        assert response.json == {"access": "admin_granted"}
        admin_view_calls.assert_called_once_with()
    else:
        if expected_status == 302:
            assert_login_redirect(response)
        admin_view_calls.assert_not_called()


@pytest.mark.parametrize("client_fixture", ["client", "user_client", "admin_client"])
def test_admin_access_denies_pending_mfa(
    request, client_fixture, admin_url, admin_view_calls, pending_mfa_session
):
    client = request.getfixturevalue(client_fixture)
    with client.session_transaction() as session:
        session.update(pending_mfa_session)

    response = client.get(admin_url)
    if client_fixture == "client":
        assert response.status_code == 401
    else:
        assert_login_redirect(response)
    admin_view_calls.assert_not_called()


@pytest.mark.parametrize("role", [Role.USER, Role.ADMIN])
def test_admin_access_denies_disabled_accounts(
    app, make_user, role, admin_url, admin_view_calls
):
    user = make_user("disabled_admin_route_account", role=role, active=False)
    client = app.test_client(user=user)

    assert_login_redirect(client.get(admin_url))
    admin_view_calls.assert_not_called()


def test_admin_access_denies_unknown_roles(
    client, admin_url, admin_view_calls, monkeypatch
):
    identity = SimpleNamespace(is_authenticated=True, is_active=True, role="UNKNOWN")
    monkeypatch.setattr("app.security.permissions.current_user", identity)

    assert client.get(admin_url).status_code == 403
    admin_view_calls.assert_not_called()


def test_admin_decorator_forwards_view_arguments(app, admin):
    @admin_required
    def view(first, *, second):
        return first, second

    with app.test_request_context():
        assert login_user(admin)
        assert view("positional", second="keyword") == ("positional", "keyword")


def test_admin_decorator_preserves_view_metadata():
    def admin_view():
        """Administrative view for the metadata test."""

    wrapped = admin_required(admin_view)

    assert wrapped.__name__ == admin_view.__name__
    assert wrapped.__doc__ == admin_view.__doc__
    assert unwrap(wrapped) is admin_view


def test_authenticated_but_inactive_identity_is_denied(
    client, protected_endpoint, monkeypatch
):
    url, view_calls, role = protected_endpoint
    identity = SimpleNamespace(is_authenticated=True, is_active=False, role=role.value)
    monkeypatch.setattr("app.security.permissions.current_user", identity)

    assert_login_redirect(client.get(url))
    view_calls.assert_not_called()


def test_existing_session_is_denied_after_account_is_disabled(
    app, make_user, protected_endpoint
):
    url, view_calls, role = protected_endpoint
    user = make_user("account_to_disable", role=role)
    client = app.test_client(user=user)

    assert client.get(url).status_code == 200
    view_calls.assert_called_once_with()
    view_calls.reset_mock()

    with app.app_context():
        account = db.session.get(User, user.id)
        account.is_active = False
        db.session.commit()

    assert_login_redirect(client.get(url))
    view_calls.assert_not_called()


def test_session_for_missing_account_is_denied(client, protected_endpoint):
    url, view_calls, _ = protected_endpoint
    with client.session_transaction() as session:
        session["_user_id"] = "1"

    assert_login_redirect(client.get(url))
    view_calls.assert_not_called()


def test_admin_post_without_csrf_token_is_rejected_by_csrf(
    admin_client, admin_post_urls, admin_view_calls, caplog
):
    _, post_url = admin_post_urls

    with caplog.at_level("INFO", logger="flask_wtf.csrf"):
        response = admin_client.post(post_url)

    assert response.status_code == 400
    assert any(
        record.name == "flask_wtf.csrf" and record.message == "The CSRF token is missing."
        for record in caplog.records
    )
    admin_view_calls.assert_not_called()


@pytest.mark.parametrize("client_fixture, expected_status", [
    ("client", 401),
    ("user_client", 403),
    ("admin_client", 200),
])
def test_admin_post_with_valid_csrf_token_is_subject_to_rbac(
    request, client_fixture, expected_status, admin_post_urls, admin_view_calls
):
    client = request.getfixturevalue(client_fixture)
    token_url, post_url = admin_post_urls
    token_response = client.get(token_url)
    assert token_response.status_code == 200

    response = client.post(post_url, data={"csrf_token": token_response.json["csrf_token"]})

    assert response.status_code == expected_status
    if expected_status == 200:
        assert response.json == {"access": "admin_granted"}
        admin_view_calls.assert_called_once_with()
    else:
        assert "Location" not in response.headers
        admin_view_calls.assert_not_called()


def test_login_redirect_does_not_copy_query_or_flash(client, protected_url, protected_view_calls):
    response = client.get(protected_url, query_string={
        "password": "Synthetic-Private-Query", "next": "https://example.invalid/",
    })
    assert_login_redirect(response)
    assert "Synthetic-Private-Query" not in response.get_data(as_text=True)
    assert "example.invalid" not in response.get_data(as_text=True)
    with client.session_transaction() as state:
        assert "next" not in state and "_flashes" not in state
    protected_view_calls.assert_not_called()
