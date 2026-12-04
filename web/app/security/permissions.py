from functools import wraps

from flask import abort, session
from flask_login import current_user

from ..extensions import login_manager
from ..models.roles import Role
from .auth_sessions import PENDING_KEYS


def _authentication_failure():
    if any(key in session for key in PENDING_KEYS):
        return "pending_mfa"
    if not current_user.is_authenticated or not current_user.is_active:
        return "unauthorized"
    if current_user.role not in (Role.USER.value, Role.ADMIN.value):
        return "unknown_role"
    return None


def navigation_permissions():
    """Expose only the permissions needed by the evaluation navigation."""
    can_evaluate = _authentication_failure() is None
    return {
        "can_evaluate": can_evaluate,
        "can_administer": can_evaluate and current_user.is_admin,
    }


def authenticated_required(view):
    """Require a fully authenticated, active user with a recognized role.

    Reject pending MFA with HTTP 401 and unknown roles with HTTP 403.
    Delegate unauthenticated or inactive identities to Flask-Login:
    GET/HEAD redirect to login; other methods return 401.
    """

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        failure = _authentication_failure()
        if failure == "pending_mfa":
            abort(401)

        if failure == "unauthorized":
            return login_manager.unauthorized()

        if failure == "unknown_role":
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
