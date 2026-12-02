import re
from html import unescape

import pytest

from app.extensions import db
from app.models import User, Role
from app.security.passwords import verify_password

from app.modules.auth.services import (
    RegistrationPersistenceError,
)


REGISTER_URL = "/auth/register"

TEST_PASSWORD = "SyntheticTestPassword123!"

GENERIC_MESSAGE = (
    "Votre demande d'inscription a été traitée."
)


def get_csrf_token(client):

    response = client.get(REGISTER_URL)

    assert response.status_code == 200

    match = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"',
        response.get_data(as_text=True),
    )

    assert match is not None

    return match.group(1)


def registration_data(client, **overrides):

    data = {
        "username": "alice",
        "email": "alice@example.com",
        "password": TEST_PASSWORD,
        "confirm_password": TEST_PASSWORD,
        "csrf_token": get_csrf_token(client),
    }

    data.update(overrides)

    return data


def test_registration_page(client):

    response = client.get(REGISTER_URL)

    assert response.status_code == 200
    assert b"csrf_token" in response.data
    assert b'name="username"' in response.data
    assert b'name="email"' in response.data
    assert b'name="password"' in response.data

    assert response.headers["Cache-Control"] == "no-store"


def test_registration_success(app, client):

    response = client.post(
        REGISTER_URL,
        data=registration_data(
            client,
            role="ADMIN",
        ),
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["Location"] == "/"

    with app.app_context():

        user = User.query.filter_by(
            username="alice"
        ).one()

        assert user.role == Role.USER.value
        assert user.is_active is True
        assert user.mfa_enabled is False

        assert verify_password(
            user.password_hash,
            TEST_PASSWORD,
        )

    with client.session_transaction() as session:

        assert "_user_id" not in session
        assert "pending_user_id" not in session
        assert TEST_PASSWORD not in str(session)

    page = client.get("/")

    assert GENERIC_MESSAGE in unescape(
        page.get_data(as_text=True)
        )


@pytest.mark.parametrize(
    "username,email",
    [
        ("ALICE", "other@example.com"),
        ("other_user", "ALICE@EXAMPLE.COM"),
    ],
)
def test_registration_duplicate(
    app,
    client,
    username,
    email,
):

    first = client.post(
        REGISTER_URL,
        data=registration_data(client),
    )

    assert first.status_code == 303

    first_page = client.get("/")

    second = client.post(
        REGISTER_URL,
        data=registration_data(
            client,
            username=username,
            email=email,
        ),
    )

    assert second.status_code == first.status_code

    assert (
        second.headers["Location"]
        == first.headers["Location"]
    )

    second_page = client.get("/")

    assert GENERIC_MESSAGE in unescape(
        first_page.get_data(as_text=True)
        )

    assert GENERIC_MESSAGE in unescape(
        second_page.get_data(as_text=True)
        )

    with app.app_context():

        assert User.query.count() == 1


def test_invalid_registration(app, client):

    response = client.post(
        REGISTER_URL,
        data=registration_data(
            client,
            confirm_password="DifferentPassword123!",
        ),
    )

    assert response.status_code == 400

    assert TEST_PASSWORD not in response.get_data(
        as_text=True
    )

    assert "DifferentPassword123!" not in response.get_data(
        as_text=True
    )

    with app.app_context():

        assert User.query.count() == 0


def test_registration_requires_csrf(app, client):

    data = registration_data(client)

    data.pop("csrf_token")

    response = client.post(
        REGISTER_URL,
        data=data,
    )

    assert response.status_code == 400

    with app.app_context():

        assert User.query.count() == 0


def test_registration_rate_limit(app, client):

    data = registration_data(client)

    for _ in range(5):

        response = client.post(
            REGISTER_URL,
            data=data,
        )

        assert response.status_code == 303

    response = client.post(
        REGISTER_URL,
        data=data,
    )

    assert response.status_code == 429

    with app.app_context():

        assert User.query.count() == 1


def test_authenticated_user_cannot_register(
    user_client,
):

    response = user_client.get(REGISTER_URL)

    assert response.status_code == 403


def test_pending_user_cannot_register(client):

    with client.session_transaction() as session:

        session["pending_user_id"] = 1

    response = client.get(REGISTER_URL)

    assert response.status_code == 403


def test_registration_persistence_failure(
    app,
    client,
    monkeypatch,
):

    def failing_registration(**kwargs):

        raise RegistrationPersistenceError(
            "Synthetic internal database error"
        )

    monkeypatch.setattr(
        "app.modules.auth.routes.register_user",
        failing_registration,
    )

    response = client.post(
        REGISTER_URL,
        data=registration_data(client),
    )

    assert response.status_code == 500

    assert b"Synthetic internal database error" not in (
        response.data
    )

    assert TEST_PASSWORD.encode() not in response.data

    with app.app_context():

        assert User.query.count() == 0
