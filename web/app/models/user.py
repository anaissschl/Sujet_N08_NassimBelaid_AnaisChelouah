from datetime import datetime, timezone

from flask_login import UserMixin

from ..extensions import db
from .roles import Role


class User(UserMixin, db.Model):

    __tablename__ = "users"

    __table_args__ = (
        db.CheckConstraint(
            "role IN ('USER', 'ADMIN')",
            name="ck_users_role"
        ),
        db.CheckConstraint(
            "NOT mfa_enabled OR mfa_secret_encrypted IS NOT NULL",
            name="ck_users_mfa_secret"
        ),
    )

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    username = db.Column(
        db.String(80),
        unique=True,
        nullable=False
    )

    email = db.Column(
        db.String(255),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    role = db.Column(
        db.String(20),
        nullable=False,
        default=Role.USER.value,
        server_default=Role.USER.value
    )

    mfa_secret_encrypted = db.Column(
        db.Text,
        nullable=True
    )

    mfa_enabled = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false()
    )

    mfa_last_used_step = db.Column(
        db.Integer,
        nullable=True
    )

    is_active = db.Column(
        db.Boolean,
        nullable=False,
        default=True,
        server_default=db.true()
    )

    # Version du cycle de vie : invalide un premier facteur vérifié
    # avant un changement de statut, même après réactivation.
    auth_epoch = db.Column(
        db.Integer,
        db.CheckConstraint("typeof(auth_epoch) = 'integer' AND auth_epoch >= 0",
                           name="ck_users_auth_epoch"),
        nullable=False,
        default=0,
        server_default="0"
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(
            timezone.utc
        ).replace(tzinfo=None)
    )

    @property
    def is_admin(self):
        return self.role == Role.ADMIN.value