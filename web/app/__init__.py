from pathlib import Path

from flask import Flask, render_template
from dotenv import load_dotenv

from .extensions import db, login_manager, csrf


def create_app(test_config=None):
    web_dir = Path(__file__).resolve().parent.parent

    load_dotenv(web_dir / ".env")

    from .config import Config

    app = Flask(
        __name__,
        instance_path=str(web_dir / "instance")
    )

    app.config.from_object(Config)

    if test_config is not None:
        app.config.update(test_config)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is missing.")

    Path(app.instance_path).mkdir(
        parents=True,
        exist_ok=True
    )

    # Initialisation des extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Importation des modules
    from .modules.auth import auth_bp
    from .modules.mfa import mfa_bp
    from .modules.evaluation import evaluation_bp
    from .modules.admin import admin_bp

    # Enregistrement des Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(mfa_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(admin_bp)

    # Page d'accueil
    @app.get("/")
    def index():
        return render_template("index.html")
    
        # Importation des modèles SQLAlchemy
    from . import models

    # Commande d'initialisation de la base
    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        print("Database initialized successfully.")

    return app