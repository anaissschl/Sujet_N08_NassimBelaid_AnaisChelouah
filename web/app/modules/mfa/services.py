"""Préparation, activation et vérification du MFA."""
import base64
import hmac
from datetime import timezone
from io import BytesIO
import re

import pyotp
import qrcode
from sqlalchemy import or_, select, update

from app.extensions import db
from app.models import AuthSession, SessionState, User
from app.security.auth_sessions import (
    PENDING_TTL, utc_now, live_pending_conditions, stage_authenticated_session,
)
from app.security.encryption import decrypt_secret, encrypt_secret


class EnrollmentUnavailable(Exception):
    """La session ou le compte ne permet plus la configuration."""


def prepare_enrollment(pending):
    """Créer au plus un secret chiffré par compte non activé.

    La mise à jour conditionnelle empêche un deuxième POST de remplacer
    un secret existant, y compris en cas de concurrence.
    """
    now = utc_now()
    live_session = select(AuthSession.id).where(
        AuthSession.id == pending.id,
        AuthSession.user_id == pending.user_id,
        AuthSession.token_hash == pending.token_hash,
        AuthSession.state == SessionState.PENDING.value,
        AuthSession.revoked_at.is_(None),
        AuthSession.created_at <= now,
        AuthSession.created_at > now - PENDING_TTL,
        AuthSession.expires_at > now,
    ).exists()

    result = db.session.execute(update(User).where(
        User.id == pending.user_id,
        User.is_active.is_(True),
        User.mfa_enabled.is_(False),
        User.mfa_secret_encrypted.is_(None),
        live_session,
    ).values(mfa_secret_encrypted=encrypt_secret(pyotp.random_base32())))
    if result.rowcount == 1:
        db.session.commit()
        return
    # Aucun changement : la requête GET suivante vérifiera à nouveau
    # la session et l'état du compte. Ne jamais remplacer le secret.
    db.session.rollback()
    raise EnrollmentUnavailable()


def enrollment_details(user):
    """Retourner la clé et le QR PNG en mémoire, uniquement pour l'inscription MFA."""
    if not user.is_active or user.mfa_enabled or not user.mfa_secret_encrypted:
        raise EnrollmentUnavailable()
    secret = decrypt_secret(user.mfa_secret_encrypted)
    if not re.fullmatch(r"[A-Z2-7]{32}", secret):
        raise ValueError("Invalid enrollment secret format")
    uri = pyotp.TOTP(secret, digits=6, interval=30).provisioning_uri(
        name=user.email, issuer_name="SécuLog"
    )
    image = qrcode.make(uri)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return secret, "data:image/png;base64," + encoded

class ActivationRejected(Exception):
    """Code invalide ou conditions de sécurité non satisfaites."""


def activate_enrollment(pending, code):
    """Activer le MFA après vérification du premier code."""
    return _complete_totp(pending, code, enrollment=True)


def verify_totp(pending, code):
    """Vérifier un code pour un compte déjà activé, sans changer son secret."""
    return _complete_totp(pending, code, enrollment=False)


def _complete_totp(pending, code, *, enrollment):
    """Valider le MFA et consommer le premier facteur dans une transaction.

    Aucun code ni secret n'est stocké dans la session. Retourne le compte et
    le nouveau jeton seulement après commit. La période courante est la seule
    acceptée; le pas TOTP est enregistré, pas le code lui-même.
    """
    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
        raise ActivationRejected()
    user = pending.user
    if (not user.is_active or user.mfa_enabled != (not enrollment)
            or not user.mfa_secret_encrypted):
        raise ActivationRejected()
    user_id, pending_id, pending_hash = user.id, pending.id, pending.token_hash
    encrypted = user.mfa_secret_encrypted
    secret = decrypt_secret(encrypted)
    if not re.fullmatch(r"[A-Z2-7]{32}", secret):
        raise ValueError("Invalid enrollment secret format")
    totp = pyotp.TOTP(secret, digits=6, interval=30)
    now = utc_now()
    step = int(now.replace(tzinfo=timezone.utc).timestamp()) // 30
    if not hmac.compare_digest(totp.at(step * 30), code):
        raise ActivationRejected()

    # Terminer la lecture avant les écritures SQLite. Toutes les valeurs lues
    # sont ensuite vérifiées à nouveau dans les prédicats SQL conditionnels.
    db.session.rollback()
    try:
        consumed = db.session.execute(update(AuthSession).where(
            *live_pending_conditions(pending_id, user_id, pending_hash, now),
        ).values(revoked_at=now).execution_options(synchronize_session=False))
        if consumed.rowcount != 1:
            raise ActivationRejected()

        # Recontrôler le temps après acquisition du verrou d'écriture SQLite.
        current = utc_now()
        if int(current.replace(tzinfo=timezone.utc).timestamp()) // 30 != step:
            raise ActivationRejected()
        live = db.session.scalar(select(AuthSession.id).where(
            AuthSession.id == pending_id,
            AuthSession.created_at <= current,
            AuthSession.created_at > current - PENDING_TTL,
            AuthSession.expires_at > current,
        ))
        if live is None:
            raise ActivationRejected()

        values = {"mfa_last_used_step": step}
        if enrollment:
            values["mfa_enabled"] = True
        accepted = db.session.execute(update(User).where(
            User.id == user_id,
            User.is_active.is_(True),
            User.mfa_enabled.is_(not enrollment),
            User.mfa_secret_encrypted == encrypted,
            or_(User.mfa_last_used_step.is_(None), User.mfa_last_used_step < step),
        ).values(**values)
         .execution_options(synchronize_session=False))
        if accepted.rowcount != 1:
            raise ActivationRejected()

        # Invalider aussi les autres sessions partielles ouvertes avant
        # l'activation : elles ne doivent pas pouvoir révéler le QR après coup.
        if enrollment:
            db.session.execute(update(AuthSession).where(
                AuthSession.user_id == user_id,
                AuthSession.state == SessionState.PENDING.value,
                AuthSession.revoked_at.is_(None),
                AuthSession.created_at <= current,
            ).values(revoked_at=current).execution_options(synchronize_session=False))
        token = stage_authenticated_session(user_id, current)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return db.session.get(User, user_id), token
