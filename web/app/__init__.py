import os
from pathlib import Path

from flask import Flask, render_template
from dotenv import load_dotenv
from cryptography.fernet import Fernet

from .extensions import (
    db,
    login_manager,
    csrf,
    limiter,
    enable_sqlite_foreign_keys,
)

from .security.headers import register_security_headers
from .security.errors import register_error_handlers


def create_app(test_config=None):

    web_dir = Path(__file__).resolve().parent.parent

    load_dotenv(web_dir / ".env")

    from .config import Config

    app = Flask(
        __name__,
        instance_path=str(web_dir / "instance")
    )

    app.config.from_object(Config)

    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY"),

        MFA_ENCRYPTION_KEY=os.getenv(
            "MFA_ENCRYPTION_KEY"
        ),

        SESSION_COOKIE_SECURE=(
            os.getenv("SESSION_COOKIE_SECURE", "1") == "1"
        ),

        RATELIMIT_STORAGE_URI=os.getenv(
            "RATELIMIT_STORAGE_URI",
            "memory://"
        )
    )

    if test_config is not None:
        app.config.update(test_config)

    # Validation des secrets
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is missing.")

    if not app.config.get("MFA_ENCRYPTION_KEY"):
        raise RuntimeError(
            "MFA_ENCRYPTION_KEY is missing."
        )

    try:
        Fernet(
            app.config["MFA_ENCRYPTION_KEY"].encode("ascii")
        )
    except (ValueError, TypeError) as exc:
        raise RuntimeError(
            "Invalid MFA encryption key."
        ) from exc

    Path(app.instance_path).mkdir(
        parents=True,
        exist_ok=True
    )

    # Initialisation des extensions
    db.init_app(app)
    enable_sqlite_foreign_keys(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # Configuration des sessions
    login_manager.session_protection = "strong"

    # Configuration de la securite
    register_security_headers(app)
    register_error_handlers(app)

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

    # Importation des modeles
    from . import models

    # Initialisation de la base
    @app.cli.command("init-db")
    def init_db():
        from .security.session_schema import upgrade_auth_epoch

        db.create_all()
        if upgrade_auth_epoch():
            print("Schema auth_epoch upgraded; existing sessions revoked.")
        print("Database initialized successfully.")

    # Provisionnement administratif hors HTTP, dans le contexte Flask CLI.
    from .modules.auth.cli import create_admin
    app.cli.add_command(create_admin)

    return app