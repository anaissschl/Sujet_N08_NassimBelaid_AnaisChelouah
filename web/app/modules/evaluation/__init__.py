from flask import Blueprint

evaluation_bp = Blueprint(
    "evaluation",
    __name__,
    url_prefix="/evaluation"
)

from . import routes
