"""Migration SQLite locale du cycle de vie des comptes (phase 3.3.4)."""
from sqlalchemy import inspect, update

from app.extensions import db
from app.models import AuthSession
from app.security.auth_sessions import utc_now, _revocation_timestamp


def upgrade_auth_epoch():
    """Ajouter la version et révoquer les sessions héritées une seule fois.

    À exécuter hors service, via init-db, après sauvegarde. Transaction DDL
    explicite pour SQLite en mode legacy : ALTER et révocation sont atomiques.
    """
    with db.engine.begin() as connection:
        if connection.dialect.name != "sqlite":
            raise RuntimeError("La migration auth_epoch exige SQLite.")
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        columns = {column["name"] for column in inspect(connection).get_columns("users")}
        if "auth_epoch" in columns:
            return False
        connection.exec_driver_sql(
            "ALTER TABLE users ADD COLUMN auth_epoch INTEGER NOT NULL DEFAULT 0 "
            "CONSTRAINT ck_users_auth_epoch CHECK (typeof(auth_epoch) = 'integer' AND auth_epoch >= 0)"
        )
        connection.execute(update(AuthSession.__table__).where(
            AuthSession.revoked_at.is_(None)
        ).values(revoked_at=_revocation_timestamp(utc_now())))
        return True
