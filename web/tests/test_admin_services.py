from dataclasses import asdict
from datetime import datetime

import pytest

from app.extensions import db
from app.models import Role, User
from app.modules.admin.services import list_user_accounts


def listing(query="", status="all", page=1):
    return list_user_accounts(query=query, status=status, page=page)


@pytest.fixture
def sample_accounts(app, admin):
    with app.app_context():
        db.session.add_all([
            User(username="Alice", email="web@example.invalid", password_hash="Synthetic-Hash-A",
                 mfa_enabled=True, mfa_secret_encrypted="Synthetic-MFA-A", created_at=datetime(2026, 2, 1)),
            User(username="Alex", email="desk@example.invalid", password_hash="Synthetic-Hash-B",
                 is_active=False, created_at=datetime(2026, 2, 1)),
            User(username="Benoît", email="team.ops@example.invalid", password_hash="Synthetic-Hash-C",
                 created_at=datetime(2026, 1, 1)),
            User(username="Nom%_/'Littéral", email="literal@example.invalid", password_hash="Synthetic-Hash-D",
                 created_at=datetime(2025, 12, 1)),
        ])
        db.session.commit()


def test_admin_only_database_returns_zero_counts(app, admin):
    with app.app_context():
        result = listing(page=9)

    assert (result.total, result.active, result.inactive, result.matches) == (0, 0, 0, 0)
    assert result.accounts == []
    assert (result.page, result.pages) == (1, 1)


def test_listing_projects_allowed_fields_and_orders_ties_by_id(app, sample_accounts):
    with app.app_context():
        result = listing()
        alice_id = db.session.scalar(db.select(User.id).where(User.username == "Alice"))

    assert (result.total, result.active, result.inactive) == (4, 3, 1)
    assert [account.username for account in result.accounts] == ["Alex", "Alice", "Benoît", "Nom%_/'Littéral"]
    assert {account.role for account in result.accounts} == {Role.USER.value}
    assert not result.accounts[0].is_active and not result.accounts[0].mfa_enabled
    assert result.accounts[1].mfa_enabled and result.accounts[2].is_active and not result.accounts[2].mfa_enabled
    assert asdict(result.accounts[1]) == {
        "id": alice_id,
        "username": "Alice", "email": "web@example.invalid", "role": "USER",
        "is_active": True, "mfa_enabled": True, "created_at": datetime(2026, 2, 1),
    }


@pytest.mark.parametrize("query, status, expected", [
    ("ALIC", "all", ["Alice"]),
    ("OPS@EXAMPLE", "all", ["Benoît"]),
    ("%", "all", ["Nom%_/'Littéral"]),
    ("_", "all", ["Nom%_/'Littéral"]),
    ("/'", "all", ["Nom%_/'Littéral"]),
    ("absent", "all", []),
    ("", "active", ["Alice", "Benoît", "Nom%_/'Littéral"]),
    ("", "inactive", ["Alex"]),
    ("ale", "inactive", ["Alex"]),
])
def test_search_and_status_keep_global_counts(app, sample_accounts, query, status, expected):
    with app.app_context():
        result = listing(query, status)

    assert [account.username for account in result.accounts] == expected
    assert result.matches == len(expected)
    assert (result.total, result.active, result.inactive) == (4, 3, 1)


def test_pagination_limits_rows_and_clamps_to_last_page(app, admin):
    with app.app_context():
        db.session.add_all([
            User(username=f"Account{number:02}", email=f"account{number:02}@example.invalid",
                 password_hash="Synthetic-Page-Hash", created_at=datetime(2026, 2, 1))
            for number in range(12)
        ])
        db.session.commit()
        first = listing()
        last = listing(page=2)
        overflow = listing(page=999_999_999)

    assert (first.matches, first.page, first.pages) == (12, 1, 2)
    assert [account.username for account in first.accounts] == [f"Account{n:02}" for n in range(11, 1, -1)]
    assert [account.username for account in last.accounts] == ["Account01", "Account00"]
    assert (last.page, last.pages) == (2, 2)
    assert overflow == last


def test_listing_does_not_flush_pending_account_changes(app, sample_accounts):
    with app.app_context():
        pending = User(username="Pending", email="pending@example.invalid", password_hash="Synthetic-Pending-Hash")
        db.session.add(pending)
        result = listing()

        assert result.total == 4
        assert pending in db.session.new and pending.id is None
