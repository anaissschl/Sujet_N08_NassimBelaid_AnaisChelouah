import hashlib

from datetime import datetime, timedelta, timezone

import pytest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import User, AuthSession, SessionState


def session_data(user_id, **overrides):

    now = datetime.now(
        timezone.utc
    ).replace(tzinfo=None)

    data = {
        "user_id": user_id,
        "token_hash": hashlib.sha256(
            b"synthetic-session-token"
        ).hexdigest(),
        "state": SessionState.PENDING.value,
        "created_at": now,
        "expires_at": now + timedelta(minutes=5),
        "revoked_at": None,
    }

    data.update(overrides)

    return data


# 1. Activation des cles etrangeres

def test_sqlite_foreign_keys_enabled(app):

    with app.app_context():

        result = db.session.execute(
            text("PRAGMA foreign_keys")
        ).scalar()

        assert result == 1


# 2. Creation des deux types de sessions

@pytest.mark.parametrize(
    "state,duration",
    [
        (SessionState.PENDING.value, 5),
        (SessionState.AUTHENTICATED.value, 30),
    ],
)
def test_auth_session_creation(
    app,
    user,
    state,
    duration,
):

    with app.app_context():

        data = session_data(
            user.id,
            state=state,
        )

        data["expires_at"] = (
            data["created_at"]
            + timedelta(minutes=duration)
        )

        auth_session = AuthSession(**data)

        db.session.add(auth_session)
        db.session.commit()

        assert auth_session.id is not None
        assert auth_session.user_id == user.id
        assert auth_session.user.id == user.id
        assert auth_session.state == state
        assert auth_session.revoked_at is None

        assert (
            auth_session.expires_at
            > auth_session.created_at
        )


# 3. Plusieurs sessions pour un utilisateur

def test_multiple_sessions_per_user(app, user):

    with app.app_context():

        first = AuthSession(
            **session_data(user.id)
        )

        second = AuthSession(
            **session_data(
                user.id,
                token_hash=hashlib.sha256(
                    b"second-synthetic-token"
                ).hexdigest(),
            )
        )

        db.session.add_all([first, second])
        db.session.commit()

        assert AuthSession.query.filter_by(
            user_id=user.id
        ).count() == 2


# 4. Unicite du hash du jeton

def test_session_token_hash_must_be_unique(
    app,
    user,
):

    with app.app_context():

        data = session_data(user.id)

        db.session.add(AuthSession(**data))
        db.session.commit()

        db.session.add(AuthSession(**data))

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()

        assert AuthSession.query.count() == 1


# 5. Contraintes d'integrite

@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"state": "INVALID"},
        {"token_hash": "too-short"},
        {"token_hash": "z" * 64},
        {"token_hash": "A" * 64},
        {"token_hash": None},
        {"expires_at": None},
    ],
)
def test_invalid_session_constraints(
    app,
    user,
    invalid_fields,
):

    with app.app_context():

        data = session_data(user.id)

        data.update(invalid_fields)

        db.session.add(AuthSession(**data))

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()

        assert AuthSession.query.count() == 0


# 6. Session avec une expiration incoherente

def test_session_invalid_expiration(app, user):

    with app.app_context():

        data = session_data(user.id)

        data["expires_at"] = (
            data["created_at"]
            - timedelta(minutes=1)
        )

        db.session.add(AuthSession(**data))

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()


# 7. Revocation anterieure a la creation

def test_session_invalid_revocation(app, user):

    with app.app_context():

        data = session_data(user.id)

        data["revoked_at"] = (
            data["created_at"]
            - timedelta(minutes=1)
        )

        db.session.add(AuthSession(**data))

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()


# 8. Revocation valide

def test_session_valid_revocation(app, user):

    with app.app_context():

        data = session_data(user.id)

        data["revoked_at"] = (
            data["created_at"]
            + timedelta(seconds=30)
        )

        auth_session = AuthSession(**data)

        db.session.add(auth_session)
        db.session.commit()

        assert auth_session.revoked_at is not None

        assert (
            auth_session.revoked_at
            >= auth_session.created_at
        )


# 9. Utilisateur inexistant

def test_session_requires_existing_user(app):

    with app.app_context():

        data = session_data(999999)

        db.session.add(AuthSession(**data))

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()

        assert AuthSession.query.count() == 0


# 10. Suppression en cascade

def test_user_deletion_removes_sessions(app, user):

    with app.app_context():

        auth_session = AuthSession(
            **session_data(user.id)
        )

        db.session.add(auth_session)
        db.session.commit()

        assert AuthSession.query.count() == 1

        stored_user = db.session.get(
            User,
            user.id,
        )

        db.session.delete(stored_user)
        db.session.commit()

        assert AuthSession.query.count() == 0
        assert User.query.count() == 0