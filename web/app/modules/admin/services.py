from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select, update

from ...extensions import db
from ...models import Role, User


PAGE_SIZE = 10
MAX_USER_ID = 2**63 - 1


@dataclass(frozen=True, slots=True)
class AccountSummary:
    id: int
    username: str
    email: str
    role: str
    is_active: bool
    mfa_enabled: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AccountListing:
    total: int
    active: int
    inactive: int
    accounts: list[AccountSummary]
    matches: int
    page: int
    pages: int


def list_user_accounts(*, query: str, status: str, page: int) -> AccountListing:
    """Read one page of USER accounts using validated search and page parameters."""
    user_role = User.role == Role.USER.value
    filters = [user_role]
    if query:
        filters.append(or_(
            User.username.icontains(query, autoescape=True),
            User.email.icontains(query, autoescape=True),
        ))
    if status != "all":
        filters.append(User.is_active.is_(status == "active"))

    with db.session.no_autoflush:
        total, active = db.session.execute(select(
            func.count(), func.count().filter(User.is_active.is_(True)),
        ).select_from(User).where(user_role)).one()
        matches = total
        if len(filters) > 1:
            matches = db.session.scalar(select(func.count()).select_from(User).where(*filters))

        pages = max(1, (matches + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(page, pages)
        accounts = []
        if matches:
            statement = (
                select(User.id, User.username, User.email, User.role, User.is_active, User.mfa_enabled, User.created_at)
                .where(*filters)
                .order_by(User.created_at.desc(), User.id.desc())
                .offset((page - 1) * PAGE_SIZE)
                .limit(PAGE_SIZE)
            )
            accounts = [AccountSummary(*row) for row in db.session.execute(statement)]

    return AccountListing(total, active, total - active, accounts, matches, page, pages)


class StatusTargetNotFound(LookupError):
    pass


class StatusTargetForbidden(PermissionError):
    pass


class InvalidStatusRequest(ValueError):
    pass


class SessionRevocationUnavailable(RuntimeError):
    pass


def _load_session_revoker():
    try:
        from ...security.auth_sessions import revoke_user_sessions
    except ModuleNotFoundError as error:
        if error.name != "app.security.auth_sessions":
            raise
        return None
    return revoke_user_sessions


def status_changes_available() -> bool:
    return _load_session_revoker() is not None


def status_target_name(*, user_id: int, actor_id: int) -> str:
    if type(user_id) is not int or not 1 <= user_id <= MAX_USER_ID:
        raise InvalidStatusRequest("Invalid target account ID.")
    if user_id == actor_id:
        raise StatusTargetForbidden

    account = db.session.execute(
        select(User.username, User.role).where(User.id == user_id)
    ).one_or_none()
    if account is None:
        raise StatusTargetNotFound
    if account.role != Role.USER.value:
        raise StatusTargetForbidden
    return account.username


def set_user_active_status(*, user_id: int, is_active: bool, actor_id: int) -> bool:
    """Set an explicit USER status and return whether it changed."""
    try:
        if type(is_active) is not bool:
            raise InvalidStatusRequest("Invalid target account status.")
        status_target_name(user_id=user_id, actor_id=actor_id)
        revoke_user_sessions = _load_session_revoker()
        if revoke_user_sessions is None:
            raise SessionRevocationUnavailable

        # Recheck the role and the current status atomically with the write.
        result = db.session.execute(
            update(User)
            .where(User.id == user_id, User.role == Role.USER.value, User.is_active.is_not(is_active))
            .values(is_active=is_active, auth_epoch=User.auth_epoch + 1)
        )
        if not result.rowcount:
            status_target_name(user_id=user_id, actor_id=actor_id)
            db.session.rollback()
            return False
        if not is_active:
            revoke_user_sessions(user_id)
        db.session.commit()
        return True
    except Exception:
        db.session.rollback()
        raise
