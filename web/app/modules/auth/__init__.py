from flask import Blueprint


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth",
)


from . import routes

@auth_bp.record_once
def configure_login_view(state):
    state.app.login_manager.login_view = "auth.login"
