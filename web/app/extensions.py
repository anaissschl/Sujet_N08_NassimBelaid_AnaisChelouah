from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


# Chargeur temporaire en attendant le modèle User
@login_manager.user_loader
def load_user(user_id):
    return None