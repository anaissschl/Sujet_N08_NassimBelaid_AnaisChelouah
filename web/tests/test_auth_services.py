import pytest

from flask import session
from flask_login import current_user
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import User, Role
from app.security.passwords import verify_password

from app.modules.auth.services import (
    register_user,
    RegistrationValidationError,
    RegistrationConflict,
    RegistrationPersistenceError,
)


TEST_PASSWORD = "SyntheticTestPassword123!"


def valid_data():
    return {
        "username": "alice",
        "email": "alice@example.com",
        "password": TEST_PASSWORD,
    }


def test_register_user_success(app):

    with app.app_context():

        user = register_user(
            username=" Alice ",
            email=" ALICE@EXAMPLE.COM ",
            password=TEST_PASSWORD,
        )

        assert user.id is not None
        assert user.username == "alice"
        assert user.email == "alice@example.com"

        assert user.role == Role.USER.value
        assert user.is_admin is False
        assert user.is_active is True

        assert user.mfa_enabled is False
        assert user.mfa_secret_encrypted is None
        assert user.mfa_last_used_step is None

        assert user.password_hash != TEST_PASSWORD
        assert user.password_hash.startswith("$argon2id$")

        assert verify_password(
            user.password_hash,
            TEST_PASSWORD,
        )

        stored_user = db.session.get(User, user.id)

        assert stored_user is not None
        assert User.query.count() == 1


@pytest.mark.parametrize(
    "username,email",
    [
        (" ALICE ", "other@example.com"),
        ("other_user", " ALICE@EXAMPLE.COM "),
    ],
)
def test_registration_duplicate(app, username, email):

    with app.app_context():

        register_user(**valid_data())

        with pytest.raises(RegistrationConflict):
            register_user(
                username=username,
                email=email,
                password=TEST_PASSWORD,
            )

        assert User.query.count() == 1

        # Vérifier que le rollback permet
        # une nouvelle transaction valide.
        register_user(
            username="bob",
            email="bob@example.com",
            password=TEST_PASSWORD,
        )

        assert User.query.count() == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("username", ""),
        ("username", "ab"),
        ("username", "invalid username"),
        ("email", "invalid-email"),
        ("password", "short"),
        ("password", "a" * 129),
        ("password", None),
    ],
)
def test_invalid_registration_data(app, field, value):

    data = valid_data()
    data[field] = value

    with app.app_context():

        with pytest.raises(RegistrationValidationError):
            register_user(**data)

        assert User.query.count() == 0


def test_registration_does_not_authenticate_user(app):

    with app.test_request_context():

        register_user(**valid_data())

        assert current_user.is_authenticated is False
        assert "_user_id" not in session
        assert "pending_user_id" not in session


def test_registration_cannot_assign_admin_role(app):

    with app.app_context():

        with pytest.raises(TypeError):
            register_user(
                **valid_data(),
                role=Role.ADMIN.value,
            )

        assert User.query.count() == 0


def test_registration_preserves_password(app):

    password = " SyntheticPassword123! "

    with app.app_context():

        user = register_user(
            username="alice",
            email="alice@example.com",
            password=password,
        )

        assert verify_password(
            user.password_hash,
            password,
        )

        assert not verify_password(
            user.password_hash,
            password.strip(),
        )


def test_registration_database_failure(app, monkeypatch):

    def failing_commit():
        raise SQLAlchemyError("Synthetic database failure")

    with app.app_context():

        monkeypatch.setattr(
            db.session,
            "commit",
            failing_commit,
        )

        with pytest.raises(RegistrationPersistenceError):
            register_user(**valid_data())

        assert User.query.count() == 0