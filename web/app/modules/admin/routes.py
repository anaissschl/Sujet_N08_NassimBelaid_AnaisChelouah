from flask import abort, render_template, request
from sqlalchemy.exc import SQLAlchemyError

from ...security.permissions import admin_required
from . import admin_bp
from .services import list_user_accounts


@admin_bp.get("/")
@admin_required
def index():
    query = request.args.get("q", "").strip()
    status = request.args.get("status", "all")
    raw_page = request.args.get("page", "1")
    if len(query) > 100 or status not in ("all", "active", "inactive"):
        abort(400)
    if len(raw_page) > 9 or not raw_page.isascii() or not raw_page.isdecimal():
        abort(400)

    page = int(raw_page)
    if page < 1:
        abort(400)

    try:
        listing = list_user_accounts(query=query, status=status, page=page)
    except SQLAlchemyError:
        abort(500)

    return render_template("admin/index.html", listing=listing, query=query, status=status)
