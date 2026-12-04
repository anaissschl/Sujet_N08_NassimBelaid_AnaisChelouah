"""Configuration, activation et vérification du MFA."""
from cryptography.fernet import InvalidToken
from flask import abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user
from flask_limiter.util import get_remote_address
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db, limiter
from app.security.auth_sessions import (
    FULL_TOKEN_KEY, get_pending_session, clear_pending_cookie,
)
from . import mfa_bp
from .forms import ActivationForm, SetupForm, VerificationForm
from .services import (
    ActivationRejected, EnrollmentUnavailable, activate_enrollment,
    enrollment_details, prepare_enrollment, verify_totp,
)


def mfa_account_limit_key():
    # Un ancien cookie révoqué ou expiré ne doit pas épuiser le quota
    # du compte. Seule une session partielle encore valide est attribuée.
    pending = get_pending_session()
    if pending is not None:
        return f"account:{pending.user_id}"
    return f"anonymous:{get_remote_address()}"


def complete_login(account, token, message):
    # Uniquement après le commit du service MFA. Renouveler le cookie.
    session.clear()
    session.permanent = True
    session[FULL_TOKEN_KEY] = token
    if account is None or not account.is_active or not account.mfa_enabled or not login_user(account, remember=False):
        session.clear()
        abort(401)
    flash(message, "success")
    return redirect(url_for("index"), code=303)


def verification_page(pending):
    form = VerificationForm()
    status = 200
    if request.method == "POST":
        if not form.validate_on_submit():
            status = 400
        else:
            try:
                account, token = verify_totp(pending, form.code.data)
            except ActivationRejected:
                db.session.rollback()
                # La même réponse couvre un code incorrect, expiré ou déjà utilisé.
                flash("Code incorrect, expiré ou déjà utilisé. Réessayez avec un nouveau code.", "danger")
                status = 401
            except (InvalidToken, ValueError, UnicodeError, SQLAlchemyError):
                db.session.rollback()
                abort(500)
            else:
                return complete_login(account, token, "Vous êtes connecté.")
        pending = get_pending_session()
        if pending is None or not pending.user.mfa_enabled:
            clear_pending_cookie()
            return redirect(url_for("auth.login"), code=303)
        form.code.data = None
    return render_template("mfa/verify.html", form=form), status


def pending_page(expected_enabled):
    if current_user.is_authenticated:
        abort(403)
    pending = get_pending_session()
    if pending is None:
        clear_pending_cookie()
        flash("Veuillez vous connecter à nouveau.", "warning")
        return redirect(url_for("auth.login"), code=303)
    if pending.user.mfa_enabled != expected_enabled:
        endpoint = "mfa.verify" if pending.user.mfa_enabled else "mfa.setup"
        return redirect(url_for(endpoint), code=303)
    if expected_enabled:
        return verification_page(pending)

    form = SetupForm()
    activation = ActivationForm()
    try:
        if request.method == "POST":
            action = request.form.get("action", "generate")
            if action == "activate":
                if not pending.user.mfa_secret_encrypted:
                    abort(400)
                if not activation.validate_on_submit():
                    status = 400
                else:
                    try:
                        account, token = activate_enrollment(pending, activation.code.data)
                    except ActivationRejected:
                        db.session.rollback()
                        flash("Code incorrect ou expiré. Réessayez avec un nouveau code.", "danger")
                        status = 401
                    else:
                        return complete_login(account, token, "Votre MFA est activé. Vous êtes connecté.")
                # Ne jamais renvoyer le code saisi. Revérifier la session après rollback.
                pending = get_pending_session()
                if pending is None or pending.user.mfa_enabled:
                    clear_pending_cookie()
                    return redirect(url_for("auth.login"), code=303)
                activation.code.data = None
                secret, qr = enrollment_details(pending.user)
                return render_template("mfa/setup.html", form=form, activation=activation,
                                       secret=secret, qr=qr), status
            if action != "generate" or not form.validate_on_submit():
                abort(400)
            if pending.user.mfa_secret_encrypted is None:
                prepare_enrollment(pending)
            return redirect(url_for("mfa.setup"), code=303)

        secret, qr = None, None
        if pending.user.mfa_secret_encrypted is not None:
            secret, qr = enrollment_details(pending.user)
        return render_template("mfa/setup.html", form=form, activation=activation, secret=secret, qr=qr)
    except EnrollmentUnavailable:
        db.session.rollback()
        if request.method == "GET":
            abort(500)
        return redirect(url_for("mfa.setup"), code=303)
    except (InvalidToken, ValueError, UnicodeError, SQLAlchemyError):
        db.session.rollback()
        # Ne jamais journaliser le secret, l'URI ou les paramètres SQL.
        abort(500)


@mfa_bp.route("/setup", methods=["GET", "POST"])
@limiter.shared_limit("5 per minute", scope="mfa-ip", methods=["POST"])
@limiter.shared_limit("10 per 15 minutes", scope="mfa-account",
                      methods=["POST"], key_func=mfa_account_limit_key)
def setup():
    return pending_page(False)


@mfa_bp.route("/verify", methods=["GET", "POST"])
@limiter.shared_limit("5 per minute", scope="mfa-ip", methods=["POST"])
@limiter.shared_limit("10 per 15 minutes", scope="mfa-account",
                      methods=["POST"], key_func=mfa_account_limit_key)
def verify():
    return pending_page(True)