"""Vérification du premier facteur, sans créer d'identité Flask-Login."""
import hashlib

from email_validator import EmailNotValidError, validate_email
from flask import request
from sqlalchemy import select, update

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


def authenticate_password(email, password):
    """Retourner un compte actif après Argon2id, ou None. Aucun login_user."""
    email = canonical_email(email)
    if email is None or not isinstance(password, str) or not 1 <= len(password) <= 128:
        return None
    user = db.session.scalar(select(User).where(User.email == email))
    stored_hash = user.password_hash if user is not None else DUMMY_HASH
    valid = verify_password(stored_hash, password)
    if user is None or not valid or not user.is_active:
        return None
    if needs_rehash(stored_hash):
        # Mise à jour conditionnelle : ne pas écraser un hash modifié entre-temps.
        result = db.session.execute(update(User).where(
            User.id == user.id, User.is_active.is_(True),
            User.password_hash == stored_hash
        ).values(password_hash=hash_password(password)))
        if result.rowcount != 1:
            db.session.rollback()
            return None
    # Le service de session effectue le commit de la transaction.
    return user
