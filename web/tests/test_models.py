from argon2 import PasswordHasher
from cryptography.fernet import Fernet

from app import create_app
from app.extensions import db, load_user
from app.models import User, Role


def test_user_model():

    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-secret",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"
    })

    with app.app_context():

        db.create_all()

        user = User(
            username="test_user",
            email="test@example.com",
            password_hash=PasswordHasher().hash(
                "SyntheticTestPassword123!"
            )
        )

        db.session.add(user)
        db.session.commit()

        assert user.id is not None
        assert user.role == Role.USER.value
        assert user.is_active is True
        assert user.mfa_enabled is False
        assert user.is_admin is False

        with app.test_request_context():
            assert load_user(str(user.id)) is None
            assert load_user("invalid") is None

        user.is_active = False
        db.session.commit()

        assert user.is_active is False

        with app.test_request_context():
            assert load_user(str(user.id)) is None