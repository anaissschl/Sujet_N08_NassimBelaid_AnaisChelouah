"""Préparation du MFA : aucune validation de code ni activation ici."""
import base64
from io import BytesIO
import re

import pyotp
import qrcode
from sqlalchemy import select, update

from app.extensions import db
from app.models import AuthSession, SessionState, User
from app.security.auth_sessions import PENDING_TTL, utc_now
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