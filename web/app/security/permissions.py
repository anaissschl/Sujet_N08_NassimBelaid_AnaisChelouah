from functools import wraps

from flask import abort, session
from flask_login import current_user

from ..extensions import login_manager
from ..models.roles import Role


def authenticated_required(view):
    """Require a fully authenticated, active user with a recognized role.

    Reject pending MFA with HTTP 401 and unknown roles with HTTP 403.
    Delegate unauthenticated or inactive identities to Flask-Login.
    """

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


def admin_required(view):
    """Apply the authentication checks, then require administrator privileges.

    Return HTTP 403 when the authenticated user is not an administrator.
    """

    @authenticated_required
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)

        return view(*args, **kwargs)

    return wrapped_view
