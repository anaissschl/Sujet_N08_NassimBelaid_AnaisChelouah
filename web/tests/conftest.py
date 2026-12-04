import pytest
import pyotp

from cryptography.fernet import Fernet
from flask_login import FlaskLoginClient, current_user

from app import create_app
from app.extensions import db
from app.models import User, Role
from app.security.passwords import hash_password
from app.security.encryption import encrypt_secret
from app.security.auth_sessions import FULL_TOKEN_KEY, stage_authenticated_session, utc_now


class ServerSessionTestClient(FlaskLoginClient):
    """Identités simulées exclusivement dans pytest, avec une session serveur."""

    def __init__(self, *args, **kwargs):
        user = kwargs.get("user")
        super().__init__(*args, **kwargs)
        if user is not None:
            with self.application.app_context():
                token = stage_authenticated_session(user.id, utc_now())
                db.session.commit()
            with self.session_transaction() as cookie:
                cookie[FULL_TOKEN_KEY] = token


@pytest.fixture
def app():

    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-secret",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SESSION_COOKIE_SECURE": False,
        "SESSION_PROTECTION": None,
        "RATELIMIT_STORAGE_URI": "memory://"
    })

    application.test_client_class = ServerSessionTestClient

    @application.get("/__test__/identity")
    def test_identity():

        if not current_user.is_authenticated:
            return {
                "authenticated": False,
                "role": None
            }

        return {
            "authenticated": True,
            "role": current_user.role
        }

    with application.app_context():
        db.create_all()

    yield application

    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def make_user(app):

    def create_user(username, role=Role.USER, active=True):

        with app.app_context():

            user = User(
                username=username,
                email=f"{username}@example.com",
                password_hash=hash_password(
                    "SyntheticTestPassword123!"
                ),
                role=role.value,
                is_active=active,
                mfa_enabled=True,
                mfa_secret_encrypted=encrypt_secret(
                    pyotp.random_base32()
                )
            )

            db.session.add(user)
            db.session.commit()
            db.session.refresh(user)
            db.session.expunge(user)

            return user

    return create_user


@pytest.fixture
def user(make_user):
    return make_user("test_user")


@pytest.fixture
def admin(make_user):
    return make_user("test_admin", Role.ADMIN)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def user_client(app, user):
    return app.test_client(user=user)


@pytest.fixture
def admin_client(app, admin):
    return app.test_client(user=admin)

from ai_test_fixtures import ai_reference_cases, fake_ai_service