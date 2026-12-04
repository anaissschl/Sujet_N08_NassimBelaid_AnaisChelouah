from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import event


db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

limiter = Limiter(
    key_func=get_remote_address
)


def enable_sqlite_foreign_keys(app):

    def set_sqlite_pragma(
        dbapi_connection,
        connection_record,
    ):
        previous_autocommit = dbapi_connection.autocommit

        try:
            dbapi_connection.autocommit = True

            cursor = dbapi_connection.cursor()

            try:
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

        finally:
            dbapi_connection.autocommit = (
                previous_autocommit
            )

    with app.app_context():

        if db.engine.dialect.name == "sqlite":

            event.listen(
                db.engine,
                "connect",
                set_sqlite_pragma,
            )


@login_manager.user_loader
def load_user(user_id):

    from .models import User

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        return None

    if not 1 <= user_id <= 2**63 - 1:
        return None

    # Une identite Flask-Login seule ne suffit plus.
    from .security.auth_sessions import get_authenticated_session

    if get_authenticated_session(user_id) is None:
        return None

    user = db.session.get(User, user_id)

    if user is None or not user.is_active:
        return None

    return user