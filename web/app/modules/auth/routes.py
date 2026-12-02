from flask import (
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user

from app.extensions import limiter

from . import auth_bp
from .forms import RegistrationForm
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

    # Réserver l'inscription aux visiteurs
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

    # Validation des données
    if not form.validate_on_submit():
        return render_template(
            "auth/register.html",
            form=form,
        ), 400

    # Création du compte
    try:
        register_user(
            username=form.username.data,
            email=form.email.data,
            password=form.password.data,
        )

    except RegistrationConflict:
        # Ne pas révéler l'existence d'un compte.
        pass

    except RegistrationValidationError:
        abort(400)

    except RegistrationPersistenceError:
        abort(500)

    # Même réponse pour une création et un doublon.
    flash(
        "Votre demande d'inscription a été traitée.",
        "info",
    )

    return redirect(
        url_for("index"),
        code=303,
    )
