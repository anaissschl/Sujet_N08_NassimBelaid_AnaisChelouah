from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

limiter = Limiter(
    key_func=get_remote_address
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

    user = db.session.get(User, user_id)

    if user is None or not user.is_active:
        return None

    return user