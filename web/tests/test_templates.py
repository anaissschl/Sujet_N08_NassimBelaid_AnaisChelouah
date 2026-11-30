from cryptography.fernet import Fernet

from app import create_app


def create_test_app():

    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-secret",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SESSION_COOKIE_SECURE": False
    })


def test_home_page():

    app = create_test_app()
    response = app.test_client().get("/")

    assert response.status_code == 200
    assert b"bootstrap.min.css" in response.data
    assert b"main.css" in response.data
    assert b"Random Forest" in response.data


def test_local_stylesheets():

    app = create_test_app()
    client = app.test_client()

    assert client.get(
        "/static/css/main.css"
    ).status_code == 200

    assert client.get(
        "/static/vendor/bootstrap/bootstrap.min.css"
    ).status_code == 200


def test_error_template():

    app = create_test_app()
    response = app.test_client().get("/unknown")

    assert response.status_code == 404
    assert b"Page introuvable" in response.data
    assert b"Retour" in response.data
    assert response.mimetype == "text/html"


def test_content_security_policy():

    app = create_test_app()
    response = app.test_client().get("/")

    policy = response.headers["Content-Security-Policy"]

    assert "'unsafe-inline'" not in policy
    assert "script-src 'self'" in policy
    assert "style-src 'self'" in policy