from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask_login import login_user

from app.security.permissions import authenticated_required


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


@pytest.fixture(params=[
    pytest.param({"pending_user_id": 1}, id="pending_user_id"),
    pytest.param({"pending_auth_at": 1_700_000_000}, id="pending_auth_at"),
    pytest.param(
        {"pending_user_id": 1, "pending_auth_at": 1_700_000_000},
        id="both_pending_keys",
    ),
])
def pending_mfa_session(request):
    return request.param


def test_anonymous_access_is_denied(client, protected_url):
    assert client.get(protected_url).status_code == 401


def test_authenticated_user_can_access(user_client, protected_url):
    response = user_client.get(protected_url)

    assert response.status_code == 200
    assert response.json == {"access": "granted"}


def test_authenticated_admin_can_access(admin_client, protected_url):
    response = admin_client.get(protected_url)

    assert response.status_code == 200
    assert response.json == {"access": "granted"}


def test_pending_mfa_is_denied(client, protected_url, pending_mfa_session):
    with client.session_transaction() as session:
        session.update(pending_mfa_session)

    assert client.get(protected_url).status_code == 401


def test_authenticated_identity_with_pending_mfa_is_denied(
    user_client, protected_url, pending_mfa_session
):
    with user_client.session_transaction() as session:
        session.update(pending_mfa_session)

    assert user_client.get(protected_url).status_code == 401


def test_disabled_account_is_denied(app, make_user, protected_url):
    user = make_user("disabled_rbac_user", active=False)
    client = app.test_client(user=user)

    assert client.get(protected_url).status_code == 401


def test_unknown_role_is_forbidden(client, protected_url, monkeypatch):
    identity = SimpleNamespace(
        is_authenticated=True,
        is_active=True,
        role="UNKNOWN",
    )
    monkeypatch.setattr("app.security.permissions.current_user", identity)

    assert client.get(protected_url).status_code == 403


def test_denied_access_does_not_execute_view(
    client, protected_url, protected_view_calls
):
    assert client.get(protected_url).status_code == 401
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
