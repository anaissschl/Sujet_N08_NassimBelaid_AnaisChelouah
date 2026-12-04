import re
import sqlite3

from email_validator import EmailNotValidError, validate_email
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.extensions import db
from app.models import User, Role
from app.security.passwords import hash_password


class RegistrationError(Exception):
    """Erreur liée à la création d'un compte."""


class RegistrationValidationError(RegistrationError):
    """Données d'inscription invalides."""


class RegistrationConflict(RegistrationError):
    """Violation d'une contrainte d'unicité."""


class RegistrationPersistenceError(RegistrationError):
    """Échec de l'enregistrement du compte."""


def register_user(
    username: str,
    email: str,
    password: str,
) -> User:
    """Inscription publique : aucun argument de rôle n'est accepté."""
    return _create_account(username, email, password, role=Role.USER)


def provision_admin(username: str, email: str, password: str) -> User:
    """Création réservée à la commande CLI locale ; jamais appelée par HTTP."""
    return _create_account(username, email, password, role=Role.ADMIN)


def _create_account(username: str, email: str, password: str, *, role: Role) -> User:
    """Partager validation, hachage et transaction sans exposer le rôle à HTTP."""

    # 1. Validation des types
    if not all(
        isinstance(value, str)
        for value in (username, email, password)
    ):
        raise RegistrationValidationError(
            "Données d'inscription invalides."
        )

    # 2. Normalisation des identifiants
    username = username.strip().lower()
    email = email.strip().lower()

    # 3. Validation côté service
    if not re.fullmatch(r"[a-z0-9_.-]{3,80}", username):
        raise RegistrationValidationError(
            "Nom d'utilisateur invalide."
        )

    if not email or len(email) > 255:
        raise RegistrationValidationError(
            "Adresse email invalide."
        )

    try:
        email = validate_email(
            email,
            check_deliverability=False,
        ).normalized.lower()
    except EmailNotValidError:
        raise RegistrationValidationError(
            "Adresse email invalide."
        ) from None

    if len(email) > 255:
        raise RegistrationValidationError(
            "Adresse email invalide."
        )

    if not 12 <= len(password) <= 128 or not password.strip():
        raise RegistrationValidationError(
            "Mot de passe invalide."
        )

    # 4. Hachage du mot de passe
    password_hash = hash_password(password)

    # 5. Construction sécurisée du compte
    user = User(
        username=username,
        email=email,
        password_hash=password_hash,
        role=role.value,
        is_active=True,
        mfa_enabled=False,
        mfa_secret_encrypted=None,
        mfa_last_used_step=None,
    )

    # 6. Enregistrement transactionnel
    try:
        db.session.add(user)
        db.session.commit()

    except IntegrityError as exc:
        db.session.rollback()

        if (
            getattr(exc.orig, "sqlite_errorcode", None)
            == sqlite3.SQLITE_CONSTRAINT_UNIQUE
        ):
            raise RegistrationConflict(
                "Impossible de créer ce compte."
            ) from None

        raise RegistrationPersistenceError(
            "Impossible d'enregistrer le compte."
        ) from None

    except SQLAlchemyError:
        db.session.rollback()

        raise RegistrationPersistenceError(
            "Impossible d'enregistrer le compte."
        ) from None

    return user