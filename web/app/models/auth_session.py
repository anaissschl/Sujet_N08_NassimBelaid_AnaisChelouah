from datetime import datetime, timezone
from enum import StrEnum

from ..extensions import db


class SessionState(StrEnum):
    PENDING = "PENDING"
    AUTHENTICATED = "AUTHENTICATED"


class AuthSession(db.Model):

    __tablename__ = "auth_sessions"

    __table_args__ = (
        db.CheckConstraint(
            "state IN ('PENDING', 'AUTHENTICATED')",
            name="ck_auth_sessions_state"
        ),
        db.CheckConstraint(
            "length(token_hash) = 64 "
            "AND token_hash NOT GLOB '*[^0-9a-f]*'",
            name="ck_auth_sessions_token_hash"
        ),
        db.CheckConstraint(
            "expires_at > created_at",
            name="ck_auth_sessions_expiration"
        ),
        db.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_auth_sessions_revocation"
        ),
    )

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "users.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    token_hash = db.Column(
        db.String(64),
        unique=True,
        nullable=False
    )

    state = db.Column(
        db.String(20),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(
            timezone.utc
        ).replace(tzinfo=None)
    )

    expires_at = db.Column(
        db.DateTime,
        nullable=False
    )

    revoked_at = db.Column(
        db.DateTime,
        nullable=True
    )

    user = db.relationship("User")