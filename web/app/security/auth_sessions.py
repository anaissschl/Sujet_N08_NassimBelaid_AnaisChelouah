"""Sessions partielles côté serveur, partagées entre auth et MFA."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from flask import has_request_context, session
from sqlalchemy import case, select, update

from app.extensions import db
from app.models import AuthSession, SessionState, User

PENDING_TTL = timedelta(minutes=5)
TOKEN_KEY = "pending_session_token"
PENDING_KEYS = (TOKEN_KEY, "pending_user_id", "pending_auth_at")


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generate_session_token():
    return secrets.token_urlsafe(32)


def hash_session_token(token):
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def clear_pending_cookie():
    for key in PENDING_KEYS:
        session.pop(key, None)


class PendingAuthRejected(Exception):
    """Le premier facteur ne correspond plus à l'état courant du compte."""


def start_pending_auth(*, user_id, auth_epoch, password_hash, replacement_hash=None):
    """Valider l'instantané et créer la session dans une écriture atomique.

    Le premier UPDATE acquiert le verrou d'écriture SQLite. Une désactivation
    ne peut plus s'intercaler entre ce contrôle et le commit de la session.
    """
    try:
        mfa_enabled = db.session.execute(update(User).where(
            User.id == user_id,
            User.is_active.is_(True),
            User.auth_epoch == auth_epoch,
            User.password_hash == password_hash,
        ).values(password_hash=(replacement_hash if replacement_hash is not None
                                else User.password_hash))
         .returning(User.mfa_enabled)
         .execution_options(synchronize_session=False)).scalar_one_or_none()
        if mfa_enabled is None:
            raise PendingAuthRejected()

        now = utc_now()
        old_hash = hash_session_token(session.get(TOKEN_KEY))
        old_user_id = session.get("pending_user_id")
        if old_hash is not None and type(old_user_id) is int:
            _revoke_token(session.get(TOKEN_KEY), SessionState.PENDING, now,
                          user_id=old_user_id)
        token = generate_session_token()
        db.session.add(AuthSession(
            user_id=user_id, token_hash=hash_session_token(token),
            state=SessionState.PENDING.value, created_at=now,
            expires_at=now + PENDING_TTL,
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    # Ne renouveler le cookie qu'après le commit réussi.
    session.clear()
    session["pending_user_id"] = user_id
    session["pending_auth_at"] = int(now.replace(tzinfo=timezone.utc).timestamp())
    session[TOKEN_KEY] = token
    return mfa_enabled


def get_pending_session():
    """Valider le cookie et la session serveur. Aucun utilisateur authentifié créé."""
    if not has_request_context():
        return None
    token_hash = hash_session_token(session.get(TOKEN_KEY))
    user_id = session.get("pending_user_id")
    auth_at = session.get("pending_auth_at")
    if token_hash is None or type(user_id) is not int or not 1 <= user_id <= 2**63 - 1 or type(auth_at) is not int:
        return None
    now = utc_now()
    row = db.session.scalar(select(AuthSession).join(User, User.id == AuthSession.user_id).where(
        AuthSession.token_hash == token_hash,
        AuthSession.user_id == user_id,
        AuthSession.state == SessionState.PENDING.value,
        AuthSession.revoked_at.is_(None),
        AuthSession.created_at <= now,
        AuthSession.expires_at > now,
        User.is_active.is_(True),
    ))
    if row is None:
        return None
    created_at = int(row.created_at.replace(tzinfo=timezone.utc).timestamp())
    if auth_at != created_at or now >= row.created_at + PENDING_TTL:
        return None
    return row


def _revocation_timestamp(now):
    # Même après un recul de l'horloge, ne laisser aucun jeton ressusciter
    # et respecter la contrainte revoked_at >= created_at.
    return case((AuthSession.created_at > now, AuthSession.created_at), else_=now)


def _revoke_token(token, state, now, *, user_id=None):
    token_hash = hash_session_token(token)
    if token_hash is None:
        return 0
    conditions = [AuthSession.token_hash == token_hash,
                  AuthSession.state == state.value,
                  AuthSession.revoked_at.is_(None)]
    if user_id is not None:
        conditions.append(AuthSession.user_id == user_id)
    result = db.session.execute(update(AuthSession).where(*conditions)
        .values(revoked_at=_revocation_timestamp(now))
        .execution_options(synchronize_session=False))
    return result.rowcount


def revoke_current_sessions():
    """Révoquer les jetons présentés par ce navigateur, sans commit.

    Le futur logout doit valider le POST et le CSRF, appeler ce service,
    effectuer le commit, puis effacer le cookie et l'identité Flask-Login.
    Ne pas confondre avec la révocation de tous les appareils du compte.
    """
    if not has_request_context():
        return 0
    now = utc_now()
    return (_revoke_token(session.get(TOKEN_KEY), SessionState.PENDING, now)
            + _revoke_token(session.get(FULL_TOKEN_KEY), SessionState.AUTHENTICATED, now))


def revoke_user_sessions(user_id):
    """Révoquer les sessions du compte; commit à faire par l'appelant.

    À appeler dans la même transaction que la désactivation administrative.
    """
    now = utc_now()
    result = db.session.execute(update(AuthSession).where(
        AuthSession.user_id == user_id,
        AuthSession.revoked_at.is_(None),
    ).values(revoked_at=_revocation_timestamp(now))
      .execution_options(synchronize_session=False))
    return result.rowcount


FULL_TOKEN_KEY = "auth_session_token"
FULL_TTL = timedelta(minutes=30)


def live_pending_conditions(pending_id, user_id, token_hash, now):
    """Conditions communes pour une consommation atomique du premier facteur."""
    return (
        AuthSession.id == pending_id,
        AuthSession.user_id == user_id,
        AuthSession.token_hash == token_hash,
        AuthSession.state == SessionState.PENDING.value,
        AuthSession.revoked_at.is_(None),
        AuthSession.created_at <= now,
        AuthSession.created_at > now - PENDING_TTL,
        AuthSession.expires_at > now,
    )


def stage_authenticated_session(user_id, now):
    """Préparer une session complète; commit à la charge du service MFA."""
    token = generate_session_token()
    db.session.add(AuthSession(
        user_id=user_id, token_hash=hash_session_token(token),
        state=SessionState.AUTHENTICATED.value, created_at=now,
        expires_at=now + FULL_TTL,
    ))
    return token


def get_authenticated_session(user_id):
    """Exiger un jeton serveur vivant en plus de l'identité Flask-Login."""
    if not has_request_context() or type(user_id) is not int or not 1 <= user_id <= 2**63 - 1:
        return None
    token_hash = hash_session_token(session.get(FULL_TOKEN_KEY))
    if token_hash is None or any(key in session for key in PENDING_KEYS):
        return None
    now = utc_now()
    return db.session.scalar(select(AuthSession).join(User, User.id == AuthSession.user_id).where(
        AuthSession.user_id == user_id,
        AuthSession.token_hash == token_hash,
        AuthSession.state == SessionState.AUTHENTICATED.value,
        AuthSession.revoked_at.is_(None),
        AuthSession.created_at <= now,
        AuthSession.created_at > now - FULL_TTL,
        AuthSession.expires_at > now,
        User.is_active.is_(True),
        User.mfa_enabled.is_(True),
    ))
