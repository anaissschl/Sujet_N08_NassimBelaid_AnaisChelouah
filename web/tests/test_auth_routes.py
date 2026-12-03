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
SUCCESS_MESSAGE = "Votre compte a été créé avec succès."

CONFLICT_MESSAGE = (
    "Impossible de créer ce compte. "
    "Veuillez utiliser d'autres identifiants."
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
    assert response.headers["Location"] == "/auth/login"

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

    page = client.get("/auth/login")

    assert SUCCESS_MESSAGE in unescape(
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

    first_page = client.get("/auth/login")

    assert SUCCESS_MESSAGE in unescape(
        first_page.get_data(as_text=True)
    )

    second = client.post(
        REGISTER_URL,
        data=registration_data(
            client,
            username=username,
            email=email,
        ),
    )

    assert second.status_code == 409

    html = unescape(
        second.get_data(as_text=True)
    )

    assert CONFLICT_MESSAGE in html
    assert SUCCESS_MESSAGE not in html
    assert "Location" not in second.headers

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

    for attempt in range(5):

        response = client.post(
            REGISTER_URL,
            data=data,
        )

        expected_status = (
            303 if attempt == 0 else 409
        )

        assert response.status_code == expected_status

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

@pytest.mark.parametrize(
    "username,email",
    [
        ("other_user", "alice@example.com"),
        ("alice", "other@example.com"),
        ("alice", "alice@example.com"),
    ],
)
def test_duplicate_registration_does_not_overwrite_account(
    app,
    client,
    username,
    email,
):

    original_password = TEST_PASSWORD
    new_password = "AnotherSyntheticPassword456!"

    # Création du compte original
    response = client.post(
        REGISTER_URL,
        data=registration_data(client),
    )

    assert response.status_code == 303

    # Sauvegarde des informations originales
    with app.app_context():

        user = User.query.filter_by(
            username="alice"
        ).one()

        original_id = user.id
        original_username = user.username
        original_email = user.email
        original_hash = user.password_hash
        original_created_at = user.created_at

    # Tentative d'inscription en double
    response = client.post(
        REGISTER_URL,
        data=registration_data(
            client,
            username=username,
            email=email,
            password=new_password,
            confirm_password=new_password,
        ),
    )

    assert response.status_code == 409

    # Vérification de la conservation du compte
    with app.app_context():

        assert User.query.count() == 1

        user = db.session.get(User, original_id)

        assert user is not None
        assert user.username == original_username
        assert user.email == original_email
        assert user.password_hash == original_hash
        assert user.created_at == original_created_at

        assert user.role == Role.USER.value
        assert user.is_active is True

        assert user.mfa_enabled is False
        assert user.mfa_secret_encrypted is None
        assert user.mfa_last_used_step is None

        # L'ancien mot de passe reste valide
        assert verify_password(
            user.password_hash,
            original_password,
        )

        # Le nouveau mot de passe est refusé
        assert not verify_password(
            user.password_hash,
            new_password,
        )