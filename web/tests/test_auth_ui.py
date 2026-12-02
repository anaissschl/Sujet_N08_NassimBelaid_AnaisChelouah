import time

import pytest


REGISTER_URL = "/auth/register"


def test_registration_link_on_homepage(client):

    response = client.get("/")

    assert response.status_code == 200
    assert b'href="/auth/register"' in response.data


def test_registration_navigation_active(client):

    response = client.get(REGISTER_URL)

    assert response.status_code == 200
    assert b'aria-current="page"' in response.data


@pytest.mark.parametrize(
    "fixture_name",
    ["user_client", "admin_client"],
)
def test_registration_link_hidden_for_authenticated_user(
    request,
    fixture_name,
):

    client = request.getfixturevalue(fixture_name)

    response = client.get("/")

    assert response.status_code == 200
    assert b'href="/auth/register"' not in response.data


def test_registration_link_hidden_during_pending_auth(
    client,
):

    with client.session_transaction() as session:

        session["pending_user_id"] = 1
        session["pending_auth_at"] = int(time.time())

    response = client.get("/")

    assert response.status_code == 200
    assert b'href="/auth/register"' not in response.data


def test_registration_security_information(client):

    response = client.get(REGISTER_URL)

    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Authentification renforcée" in html
    assert "authentification à deux facteurs" in html
    assert "12 et 128 caractères" in html


def test_registration_password_visibility_controls(client):

    response = client.get(REGISTER_URL)

    html = response.get_data(as_text=True)

    assert response.status_code == 200

    assert html.count("data-password-toggle") == 2

    assert html.count(
        'autocomplete="new-password"'
    ) == 2

    assert 'aria-controls="password"' in html

    assert 'aria-controls="confirm_password"' in html