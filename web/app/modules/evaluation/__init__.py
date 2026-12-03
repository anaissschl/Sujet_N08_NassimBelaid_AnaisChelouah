from flask import Blueprint

from ...security.permissions import navigation_permissions

evaluation_bp = Blueprint(
    "evaluation",
    __name__,
    url_prefix="/evaluation"
)

evaluation_bp.app_context_processor(navigation_permissions)

from . import routes
