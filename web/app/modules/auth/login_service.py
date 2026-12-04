"""Vérification du premier facteur, sans créer d'identité Flask-Login."""
import hashlib
from dataclasses import dataclass

from email_validator import EmailNotValidError, validate_email
from flask import request
from sqlalchemy import select

from app.extensions import db
from app.models import User
from app.security.passwords import hash_password, verify_password, needs_rehash

# Hash synthétique public : même coût Argon2id que les comptes.
DUMMY_HASH = '$argon2id$v=19$m=65536,t=3,p=4$pgZrKeQ6h+5KGM5mXl0U5w$w3GpGxwfnNFmXyVXRFL0dT2PsZKMUGajbs7FayGqBdo'


def canonical_email(value):
    if not isinstance(value, str) or len(value) > 255:
        return None
    try:
        return validate_email(value.strip().lower(),
                              check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return None


def login_limit_key():
    email = canonical_email(request.form.get("email", ""))
    return hashlib.sha256((email or "invalid-email").encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class VerifiedPassword:
    """Instantané interne du premier facteur, jamais placé dans un cookie."""
    user_id: int
    auth_epoch: int
    password_hash: str
    replacement_hash: str | None


def authenticate_password(email, password):
    """Vérifier Argon2id sans conserver une transaction de lecture ouverte."""
    email = canonical_email(email)
    if email is None or not isinstance(password, str) or not 1 <= len(password) <= 128:
        return None
    account = db.session.execute(select(
        User.id, User.password_hash, User.is_active, User.auth_epoch,
    ).where(User.email == email)).one_or_none()
    # Les valeurs sont scalaires et restent stables après rollback. Ne pas
    # bloquer les écritures SQLite pendant le calcul coûteux Argon2id.
    db.session.rollback()
    stored_hash = account.password_hash if account is not None else DUMMY_HASH
    valid = verify_password(stored_hash, password)
    if account is None or not valid or not account.is_active:
        return None
    replacement = hash_password(password) if needs_rehash(stored_hash) else None
    return VerifiedPassword(account.id, account.auth_epoch, stored_hash, replacement)
