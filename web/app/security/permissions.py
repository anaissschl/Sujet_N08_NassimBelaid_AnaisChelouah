from functools import wraps

from flask import abort, session
from flask_login import current_user

from ..extensions import login_manager
from ..models.roles import Role


def authenticated_required(view):
    """Restrict access to fully authenticated active users."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "pending_user_id" in session or "pending_auth_at" in session:
            abort(401)

        if not current_user.is_authenticated:
            return login_manager.unauthorized()

        if not current_user.is_active:
            return login_manager.unauthorized()

        if current_user.role not in (Role.USER.value, Role.ADMIN.value):
            abort(403)

        return view(*args, **kwargs)

    return wrapped_view
