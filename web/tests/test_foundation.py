import pytest

from cryptography.fernet import Fernet
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.extensions import db
from app.models import User
from app.security.passwords import hash_password


def build_test_config():
    return {
        "TESTING": True,
        "SECRET_KEY": "foundation-test-secret",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SESSION_COOKIE_SECURE": True,
        "RATELIMIT_STORAGE_URI": "memory://"
    }


@pytest.fixture
def foundation_app():
    return create_app(build_test_config())

# 1. Architecture Flask

def test_application_factory(foundation_app):

    expected_blueprints = {
        "auth",
        "mfa",
        "evaluation",
        "admin"
    }

    assert set(foundation_app.blueprints) == expected_blueprints

    assert "sqlalchemy" in foundation_app.extensions
    assert "csrf" in foundation_app.extensions
    assert "limiter" in foundation_app.extensions
    assert foundation_app.login_manager is not None

    response = foundation_app.test_client().get("/")

    assert response.status_code == 200


# 2. Initialisation de la base de donnees

def test_database_initialization(foundation_app):

    runner = foundation_app.test_cli_runner()

    result = runner.invoke(args=["init-db"])

    assert result.exit_code == 0

    with foundation_app.app_context():

        tables = inspect(db.engine).get_table_names()

        assert set(tables) == {
            "users",
            "auth_sessions"
}

# 3. Isolation des routes de test

def test_no_test_routes(foundation_app):

    client = foundation_app.test_client()

    assert client.get("/__test__/identity").status_code == 404
    assert client.get("/test-limiter").status_code == 404
    assert client.post("/test-csrf").status_code in (400, 404)

    routes = {
        rule.rule
        for rule in foundation_app.url_map.iter_rules()
    }

    assert "/__test__/identity" not in routes
    assert "/test-limiter" not in routes
    assert "/test-csrf" not in routes


# 4. Configuration securisee des cookies

def test_https_security(foundation_app):

    assert foundation_app.config["SESSION_COOKIE_HTTPONLY"]
    assert foundation_app.config["SESSION_COOKIE_SECURE"]

    assert (
        foundation_app.config["SESSION_COOKIE_SAMESITE"]
        == "Lax"
    )

    assert foundation_app.login_manager.session_protection == "strong"

    response = foundation_app.test_client().get(
        "/",
        base_url="https://localhost"
    )

    assert "Strict-Transport-Security" in response.headers

    assert response.headers["Cache-Control"] == "no-store"


# 5. Validation des cles secretes

@pytest.mark.parametrize("key, value", [
    ("SECRET_KEY", None),
    ("MFA_ENCRYPTION_KEY", None),
    ("MFA_ENCRYPTION_KEY", "invalid-key")
])
def test_invalid_security_configuration(key, value):

    config = build_test_config()
    config[key] = value

    with pytest.raises(RuntimeError):
        create_app(config)


# 6. Contraintes d'integrite SQLite

@pytest.mark.parametrize("invalid_fields", [
    {"username": "existing_user"},
    {"email": "existing@example.com"},
    {"role": "SUPERADMIN"},
    {
        "mfa_enabled": True,
        "mfa_secret_encrypted": None
    }
])
def test_database_constraints(
    foundation_app,
    invalid_fields
):

    with foundation_app.app_context():

        db.create_all()

        password_hash = hash_password(
            "SyntheticPassword123!"
        )

        existing_user = User(
            username="existing_user",
            email="existing@example.com",
            password_hash=password_hash
        )

        db.session.add(existing_user)
        db.session.commit()

        data = {
            "username": "new_user",
            "email": "new@example.com",
            "password_hash": password_hash
        }

        data.update(invalid_fields)

        invalid_user = User(**data)

        db.session.add(invalid_user)

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()

        assert db.session.query(User).count() == 1