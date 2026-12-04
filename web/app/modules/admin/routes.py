from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import SQLAlchemyError

from ...security.permissions import admin_required
from . import admin_bp
from .forms import AccountStatusForm, valid_status_values
from .services import (
    InvalidStatusRequest,
    SessionRevocationUnavailable,
    StatusTargetForbidden,
    StatusTargetNotFound,
    list_user_accounts,
    set_user_active_status,
    status_changes_available,
    status_target_name,
)


STATUS_UNAVAILABLE_MESSAGE = "La modification du statut est momentanément indisponible."


def _listing_criteria():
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
    return {"q": query, "status": status, "page": page}


@admin_bp.get("/")
@admin_required
def index():
    criteria = _listing_criteria()
    try:
        listing = list_user_accounts(
            query=criteria["q"], status=criteria["status"], page=criteria["page"]
        )
        actions_available = status_changes_available()
    except (SQLAlchemyError, ImportError):
        abort(500)

    return render_template(
        "admin/index.html", listing=listing, query=criteria["q"], status=criteria["status"],
        actions_available=actions_available,
    )


def _status_unavailable():
    return render_template(
        "errors/error.html", status=503, message=STATUS_UNAVAILABLE_MESSAGE
    ), 503


@admin_bp.get("/users/<int:user_id>/status/confirm")
@admin_required
def confirm_status(user_id):
    criteria = _listing_criteria()
    target_values = request.args.getlist("is_active")
    if not valid_status_values(target_values):
        abort(400)
    try:
        username = status_target_name(user_id=user_id, actor_id=current_user.id)
        if not status_changes_available():
            return _status_unavailable()
    except InvalidStatusRequest:
        abort(400)
    except StatusTargetNotFound:
        abort(404)
    except StatusTargetForbidden:
        abort(403)
    except (SQLAlchemyError, ImportError):
        abort(500)

    form = AccountStatusForm(is_active=target_values[0])
    return render_template(
        "admin/confirm_status.html", form=form, user_id=user_id, username=username,
        activating=target_values[0] == "1", criteria=criteria,
    )


@admin_bp.post("/users/<int:user_id>/status")
@admin_required
def set_active(user_id):
    criteria = _listing_criteria()
    form = AccountStatusForm()
    if not form.validate_on_submit():
        abort(400)

    is_active = form.is_active.data == "1"
    try:
        changed = set_user_active_status(user_id=user_id, is_active=is_active, actor_id=current_user.id)
    except InvalidStatusRequest:
        abort(400)
    except StatusTargetNotFound:
        abort(404)
    except StatusTargetForbidden:
        abort(403)
    except SessionRevocationUnavailable:
        return _status_unavailable()
    except Exception:
        abort(500)

    if changed:
        message = "Le compte utilisateur a été réactivé." if is_active else "Le compte utilisateur a été désactivé."
        flash(message, "success")
    else:
        message = "Le compte est déjà actif." if is_active else "Le compte est déjà désactivé."
        flash(message, "info")
    return redirect(url_for("admin.index", **criteria), code=303)
