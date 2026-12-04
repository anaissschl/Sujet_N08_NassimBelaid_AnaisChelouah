"""Commande CLI réelle : création, validation, confidentialité et atomicité."""
import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import AuthSession, Role, User
from app.modules.auth.services import register_user
from app.security.passwords import verify_password

PASSWORD = " SyntheticAdminPassword123! "


def invoke(app, username="new_admin", email="new_admin@example.com", password=PASSWORD, confirmation=None):
    if confirmation is None:
        confirmation = password
    return app.test_cli_runner().invoke(args=["create-admin"], input=(
        f"{username}\n{email}\n{password}\n{confirmation}\n"
    ))


def test_create_admin_success(app):
    result = invoke(app, username=" New_Admin ", email=" NEW_ADMIN@EXAMPLE.COM ")
    assert result.exit_code == 0, result.output
    assert "Compte ADMIN créé" in result.output
    assert PASSWORD.strip() not in result.output
    with app.app_context():
        admin = User.query.one()
        assert (admin.username, admin.email, admin.role) == ("new_admin", "new_admin@example.com", Role.ADMIN.value)
        assert admin.is_active and admin.auth_epoch == 0
        assert not admin.mfa_enabled
        assert admin.mfa_secret_encrypted is None and admin.mfa_last_used_step is None
        assert admin.password_hash.startswith("$argon2id$")
        assert verify_password(admin.password_hash, PASSWORD)
        assert not verify_password(admin.password_hash, PASSWORD.strip())
        assert AuthSession.query.count() == 0


@pytest.mark.parametrize("field,value", [
    ("username", "ab"), ("username", "invalid name"),
    ("email", "invalid-email"), ("password", "short"),
    ("password", "x" * 129), ("password", " " * 12),
])
def test_create_admin_rejects_invalid_fields(app, field, value):
    result = invoke(app, **{field: value})
    assert result.exit_code != 0
    assert "invalide" in result.output
    assert PASSWORD.strip() not in result.output
    with app.app_context():
        assert User.query.count() == AuthSession.query.count() == 0


def test_create_admin_confirmation_mismatch(app):
    confirmation = "SyntheticDifferentPassword456!"
    result = invoke(app, confirmation=confirmation)
    assert result.exit_code != 0
    assert "ne correspondent pas" in result.output
    assert PASSWORD.strip() not in result.output and confirmation not in result.output
    with app.app_context():
        assert User.query.count() == 0


@pytest.mark.parametrize("field", ["username", "email"])
def test_duplicate_never_promotes_or_overwrites_existing_user(app, field):
    with app.app_context():
        existing = register_user("existing_user", "existing@example.com", PASSWORD)
        before = (existing.id, existing.username, existing.email, existing.role, existing.password_hash, existing.auth_epoch)
    value = " EXISTING_USER " if field == "username" else " EXISTING@EXAMPLE.COM "
    result = invoke(app, **{field: value})
    assert result.exit_code != 0
    assert "déjà utilisés" in result.output
    assert PASSWORD.strip() not in result.output
    with app.app_context():
        existing = User.query.one()
        assert (existing.id, existing.username, existing.email, existing.role, existing.password_hash, existing.auth_epoch) == before
        assert existing.role == Role.USER.value
        assert AuthSession.query.count() == 0
    # Le rollback doit permettre une création ultérieure, sans toucher à USER.
    assert invoke(app).exit_code == 0


def test_create_admin_rolls_back_on_persistence_failure(app, monkeypatch):
    def failing_commit():
        # Exécuter l'INSERT avant d'injecter l'erreur ; vérifier le rollback réel.
        db.session.flush()
        raise SQLAlchemyError("Synthetic-Private-Database-Detail")
    monkeypatch.setattr(db.session, "commit", failing_commit)
    result = invoke(app)
    assert result.exit_code != 0
    assert "Impossible de créer le compte" in result.output
    assert "Synthetic-Private-Database-Detail" not in result.output
    assert PASSWORD.strip() not in result.output
    with app.app_context():
        assert User.query.count() == 0


def test_create_admin_has_no_password_argument_or_http_route(app):
    help_result = app.test_cli_runner().invoke(args=["create-admin", "--help"])
    assert help_result.exit_code == 0
    assert "--password" not in help_result.output
    rejected = app.test_cli_runner().invoke(args=["create-admin", "--password", "synthetic"])
    assert rejected.exit_code != 0
    assert not any("create-admin" in rule.rule for rule in app.url_map.iter_rules())
    with app.app_context():
        assert User.query.count() == 0


def test_create_admin_refuses_unmasked_password_fallback(app, monkeypatch):
    import warnings
    from getpass import GetPassWarning
    from app.modules.auth import cli

    original = cli.click.prompt

    def prompt(*args, **kwargs):
        if kwargs.get("hide_input"):
            warnings.warn("Synthetic unavailable masked input", GetPassWarning)
            pytest.fail("Unmasked input must not be reached")
        return original(*args, **kwargs)

    monkeypatch.setattr(cli.click, "prompt", prompt)
    result = invoke(app)
    assert result.exit_code != 0
    assert "terminal interactif" in result.output
    assert PASSWORD.strip() not in result.output
    with app.app_context():
        assert User.query.count() == 0
