"""Configuration MFA; activation et vérification restent à implémenter."""
from cryptography.fernet import InvalidToken
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db, limiter
from app.security.auth_sessions import get_pending_session, clear_pending_cookie
from . import mfa_bp
from .forms import SetupForm
from .services import EnrollmentUnavailable, enrollment_details, prepare_enrollment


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
        return render_template("mfa/pending.html", enrolled=True)

    form = SetupForm()
    try:
        if request.method == "POST":
            if not form.validate_on_submit():
                abort(400)
            if pending.user.mfa_secret_encrypted is None:
                prepare_enrollment(pending)
            return redirect(url_for("mfa.setup"), code=303)

        secret, qr = None, None
        if pending.user.mfa_secret_encrypted is not None:
            secret, qr = enrollment_details(pending.user)
        return render_template("mfa/setup.html", form=form, secret=secret, qr=qr)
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
@limiter.limit("5 per minute", methods=["POST"])
def setup():
    return pending_page(False)


@mfa_bp.get("/verify")
def verify():
    return pending_page(True)