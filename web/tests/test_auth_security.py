import logging
from multiprocessing.reduction import duplicate
import re
import time

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib import response

import pytest

from cryptography.fernet import Fernet

from app import create_app
from app.extensions import db
from app.models import User, Role
from app.security.passwords import verify_password
from app.modules.auth import services
from app.modules.auth.services import (
    register_user,
    RegistrationConflict,
)


REGISTER_URL = "/auth/register"

TEST_PASSWORD = "SyntheticSecurityPassword123!"


def registration_data(client, **overrides):

    response = client.get(REGISTER_URL)

    assert response.status_code == 200

    match = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"',
        response.get_data(as_text=True),
    )

    assert match is not None

    data = {
        "username": "security_user",
        "email": "security@example.com",
        "password": TEST_PASSWORD,
        "confirm_password": TEST_PASSWORD,
        "csrf_token": match.group(1),
    }

    data.update(overrides)

    return data


# 1. Protection contre les inscriptions concurrentes

@pytest.mark.parametrize(
    "username,email",
    [
        ("concurrent_user", "other@example.com"),
        ("other_user", "concurrent@example.com"),
    ],
)
def test_concurrent_registration(
    tmp_path,
    monkeypatch,
    username,
    email,
):

    database_path = tmp_path / "concurrency.sqlite3"

    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-concurrency-secret",
        "MFA_ENCRYPTION_KEY": (
            Fernet.generate_key().decode()
        ),
        "SQLALCHEMY_DATABASE_URI": (
            f"sqlite:///{database_path.as_posix()}"
        ),
        "SESSION_COOKIE_SECURE": False,
        "RATELIMIT_STORAGE_URI": "memory://",
    })

    with application.app_context():
        db.create_all()

    barrier = Barrier(2)
    original_hash_password = services.hash_password

    def synchronized_hash(password):

        result = original_hash_password(password)

        # Les deux inscriptions doivent atteindre
        # cette étape avant leur insertion en base.
        barrier.wait(timeout=15)

        return result

    monkeypatch.setattr(
        services,
        "hash_password",
        synchronized_hash,
    )

    def attempt_registration(user_name, user_email):

        with application.app_context():

            try:

                register_user(
                    username=user_name,
                    email=user_email,
                    password=TEST_PASSWORD,
                )

                return "created"

            except RegistrationConflict:

                return "conflict"

    try:

        with ThreadPoolExecutor(max_workers=2) as executor:

            first = executor.submit(
                attempt_registration,
                "concurrent_user",
                "concurrent@example.com",
            )

            second = executor.submit(
                attempt_registration,
                username,
                email,
            )

            results = [
                first.result(timeout=30),
                second.result(timeout=30),
            ]

        assert sorted(results) == [
            "conflict",
            "created",
        ]

        with application.app_context():

            assert User.query.count() == 1

    finally:

        with application.app_context():

            db.session.remove()
            db.engine.dispose()


# 2. Vérification du sel aléatoire Argon2id

def test_identical_passwords_have_different_hashes(app):

    with app.app_context():

        first = register_user(
            username="first_user",
            email="first@example.com",
            password=TEST_PASSWORD,
        )

        second = register_user(
            username="second_user",
            email="second@example.com",
            password=TEST_PASSWORD,
        )

        assert first.password_hash != second.password_hash

        assert verify_password(
            first.password_hash,
            TEST_PASSWORD,
        )

        assert verify_password(
            second.password_hash,
            TEST_PASSWORD,
        )


# 3. Manipulation des attributs sensibles

def test_registration_ignores_privileged_fields(app, client):

    data = registration_data(
        client,
        role="ADMIN",
        is_admin="true",
        is_active="false",
        mfa_enabled="true",
        mfa_secret_encrypted="fake-secret",
        mfa_last_used_step="999999",
    )

    response = client.post(
        REGISTER_URL,
        data=data,
    )

    assert response.status_code == 303

    with app.app_context():

        user = User.query.filter_by(
            username="security_user"
        ).one()

        assert user.role == Role.USER.value
        assert user.is_admin is False
        assert user.is_active is True

        assert user.mfa_enabled is False
        assert user.mfa_secret_encrypted is None
        assert user.mfa_last_used_step is None


# 4. Jeton CSRF falsifié

def test_registration_rejects_forged_csrf_token(app, client):

    data = registration_data(client)

    data["csrf_token"] = "forged-invalid-token"

    response = client.post(
        REGISTER_URL,
        data=data,
    )

    assert response.status_code == 400

    with app.app_context():

        assert User.query.count() == 0


# 5. Inscription pendant une authentification partielle

def test_pending_user_cannot_submit_registration(
    app,
    client,
    user,
):

    data = registration_data(client)

    with client.session_transaction() as session:

        session["pending_user_id"] = user.id
        session["pending_auth_at"] = int(time.time())

    response = client.post(
        REGISTER_URL,
        data=data,
    )

    assert response.status_code == 403

    with app.app_context():

        assert User.query.count() == 1

        assert User.query.filter_by(
            username="security_user"
        ).first() is None


# 6. Confidentialité des données sensibles

def test_registration_does_not_expose_secrets(
    app,
    client,
    caplog,
    capsys,
):

    data = registration_data(client)

    caplog.clear()

    with caplog.at_level(logging.INFO, logger="app"):

        response = client.post(
            REGISTER_URL,
            data=data,
            follow_redirects=True,
        )

        duplicate = client.post(
            REGISTER_URL,
            data=data,
            follow_redirects=True,
        )

    assert response.status_code == 200
    assert duplicate.status_code == 409

    assert response.history[0].status_code == 303
    assert not duplicate.history

    with app.app_context():

        user = User.query.filter_by(
            username="security_user"
        ).one()

        password_hash = user.password_hash

        assert password_hash != TEST_PASSWORD

    sensitive_values = [
        TEST_PASSWORD,
        password_hash,
    ]

    for value in sensitive_values:

        for result in (response, duplicate):

            for page in (*result.history, result):

                assert value not in page.get_data(
                    as_text=True
                )

                assert value not in str(page.headers)

        assert value not in caplog.text

    captured = capsys.readouterr()

    for value in sensitive_values:

        assert value not in captured.out
        assert value not in captured.err

    with client.session_transaction() as session:

        for value in sensitive_values:

            assert value not in str(dict(session))

        assert "_user_id" not in session
        assert "pending_user_id" not in session