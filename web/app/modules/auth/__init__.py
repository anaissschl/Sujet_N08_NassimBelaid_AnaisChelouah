from flask import Blueprint, abort, redirect, request, url_for


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth",
)


from . import routes

@auth_bp.record_once
def configure_login_view(state):
    manager = state.app.login_manager
    manager.login_view = "auth.login"
    manager.unauthorized_handler(authentication_required_response)


def authentication_required_response():
    """Refus sans fuite de paramètres ni flash en session."""
    if request.method in ("GET", "HEAD"):
        return redirect(url_for("auth.login"), code=302)
    abort(401)
