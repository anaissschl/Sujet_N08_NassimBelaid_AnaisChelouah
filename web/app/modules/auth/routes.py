from flask import (
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, logout_user

from app.extensions import limiter

from . import auth_bp
from .forms import RegistrationForm, LoginForm
from sqlalchemy.exc import SQLAlchemyError
from app.extensions import db
from app.security.auth_sessions import (
    FULL_TOKEN_KEY, FULL_TTL, start_pending_auth, get_pending_session, clear_pending_cookie,
    get_authenticated_session, revoke_current_sessions, PendingAuthRejected,
)
from app.security.permissions import authenticated_required
from .login_service import authenticate_password, login_limit_key
from .services import (
    register_user,
    RegistrationConflict,
    RegistrationValidationError,
    RegistrationPersistenceError,
)


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def register():
    """Afficher et traiter le formulaire d'inscription."""

    if current_user.is_authenticated:
        abort(403)

    if "pending_user_id" in session:
        abort(403)

    form = RegistrationForm()

    if request.method == "GET":
        return render_template(
            "auth/register.html",
            form=form,
        )

    if not form.validate_on_submit():
        return render_template(
            "auth/register.html",
            form=form,
        ), 400

    try:
        register_user(
            username=form.username.data,
            email=form.email.data,
            password=form.password.data,
        )

    except RegistrationConflict:

        flash(
            "Impossible de créer ce compte. "
            "Veuillez utiliser d'autres identifiants.",
            "danger",
        )

        return render_template(
            "auth/register.html",
            form=form,
        ), 409

    except RegistrationValidationError:
        abort(400)

    except RegistrationPersistenceError:
        abort(500)

    flash(
        "Votre compte a été créé avec succès.",
        "success",
    )

    return redirect(
        url_for("auth.login"),
        code=303,
    )


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
@limiter.limit("10 per 15 minutes", methods=["POST"], key_func=login_limit_key)
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"), code=303)

    form = LoginForm()
    if request.method == "GET":
        pending = get_pending_session()
        if pending is None:
            clear_pending_cookie()
        return render_template("auth/login.html", form=form, pending=pending)

    if not form.validate_on_submit():
        return render_template("auth/login.html", form=form, pending=None), 400

    try:
        proof = authenticate_password(form.email.data, form.password.data)
        if proof is None:
            raise PendingAuthRejected()
        mfa_enabled = start_pending_auth(
            user_id=proof.user_id, auth_epoch=proof.auth_epoch,
            password_hash=proof.password_hash, replacement_hash=proof.replacement_hash,
        )
    except PendingAuthRejected:
        db.session.rollback()
        flash("Identifiants incorrects ou connexion impossible.", "danger")
        return render_template("auth/login.html", form=form, pending=None), 401
    except SQLAlchemyError:
        db.session.rollback()
        abort(500)

    endpoint = "mfa.verify" if mfa_enabled else "mfa.setup"
    # Ne pas utiliser le paramètre next : destinations internes imposées.
    return redirect(url_for(endpoint), code=303)


@auth_bp.before_app_request
def discard_invalid_full_cookie():
    """Ne pas conserver l'identité d'une session serveur invalide.

    Les sessions partielles sont encore contrôlées par les routes MFA et login.
    Préserver le CSRF et les messages flash; aucun accès n'est accordé ici.
    """
    # Laisser logout révoquer les jetons présentés même si leur identité
    # est déjà invalide. Le CSRF global contrôle toujours ce POST.
    if request.endpoint == "auth.logout":
        return
    if FULL_TOKEN_KEY not in session and "_user_id" not in session:
        return
    if current_user.is_authenticated:
        return
    for key in (FULL_TOKEN_KEY, "_user_id", "_fresh", "_id", "_remember_seconds"):
        session.pop(key, None)
    clear_pending_cookie()
    session.permanent = False
    # Ne jamais restaurer une identité via un ancien cookie remember-me.
    session["_remember"] = "clear"


@auth_bp.get("/profile")
@authenticated_required
def profile():
    """Profil en lecture seule, réservé au titulaire de la session complète."""
    live = get_authenticated_session(current_user.id)
    if live is None:
        abort(401)

    # Liste blanche : aucun hash, secret MFA, jeton ou identifiant de session.
    account = {
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role,
        "created_at": current_user.created_at,
        "mfa_enabled": current_user.mfa_enabled,
        "is_active": current_user.is_active,
    }
    access = {
        "created_at": live.created_at,
        "expires_at": min(live.expires_at, live.created_at + FULL_TTL),
    }
    return render_template("auth/profile.html", account=account, access=access)


@auth_bp.post("/logout")
def logout():
    """Révoquer les sessions présentées avant d'effacer le navigateur.

    Le CSRF global protège ce POST. Pas de login_required : une session
    partielle ou déjà expirée doit aussi pouvoir être abandonnée.
    """
    try:
        revoke_current_sessions()
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        # Ne pas annoncer une déconnexion dont la révocation a échoué.
        abort(500)

    logout_user()
    session.clear()
    # Flask-Login supprimera aussi un éventuel ancien cookie remember-me.
    session["_remember"] = "clear"
    flash("Vous avez été déconnecté.", "success")
    return redirect(url_for("auth.login"), code=303)
