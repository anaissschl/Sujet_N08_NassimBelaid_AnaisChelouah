from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select

from ...extensions import db
from ...models import Role, User


PAGE_SIZE = 10


@dataclass(frozen=True, slots=True)
class AccountSummary:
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
                select(User.username, User.email, User.role, User.is_active, User.mfa_enabled, User.created_at)
                .where(*filters)
                .order_by(User.created_at.desc(), User.id.desc())
                .offset((page - 1) * PAGE_SIZE)
                .limit(PAGE_SIZE)
            )
            accounts = [AccountSummary(*row) for row in db.session.execute(statement)]

    return AccountListing(total, active, total - active, accounts, matches, page, pages)
