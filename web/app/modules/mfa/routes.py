"""Points d'entrée provisoires : aucune activation ni validation TOTP ici."""
from flask import abort, flash, redirect, render_template, url_for
from flask_login import current_user

from app.security.auth_sessions import get_pending_session, clear_pending_cookie
from . import mfa_bp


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
    return render_template("mfa/pending.html", enrolled=expected_enabled)


@mfa_bp.get("/setup")
def setup():
    return pending_page(False)


@mfa_bp.get("/verify")
def verify():
    return pending_page(True)
