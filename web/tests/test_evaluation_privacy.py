from hashlib import sha1, sha256, sha512
from html import escape, unescape
from re import search
from urllib.parse import quote_plus, unquote_plus
from unittest.mock import Mock
import tempfile

import pytest
from flask import session, template_rendered
from flask_wtf.csrf import generate_csrf
from sqlalchemy import event, inspect

from app.extensions import db
from app.modules.evaluation import routes, services
from app.modules.evaluation.services import EvaluationUnavailableError


URL = "/evaluation/"
MARKER = "Synthetic-Privacy-6f94"
PASSWORD = f"  {MARKER}é🔐<&\"'+  "


def form_token(client):
    response = client.get(URL)
    assert response.status_code == 200
    return search(r'name="csrf_token"[^>]*value="([^"]+)"', response.get_data(as_text=True))[1]


def assert_no_sensitive_data(surface, password=PASSWORD):
    """Détecte des traces en clair, encodées, hachées ou structurées."""
    decoded = unquote_plus(unescape(surface))
    for value in (surface, decoded):
        assert password not in value
        assert MARKER not in value
        assert escape(password) not in value
        assert quote_plus(password) not in value
        for digest in (sha1, sha256, sha512):
            assert digest(password.encode("utf-8")).hexdigest() not in value.lower()
        # Noms distinctifs des caractéristiques, pas leurs valeurs isolées.
        for name in ("lowercase_count", "uppercase_count", "digit_count",
                     "special_count", "unique_ratio", "max_repetition",
                     "character_types", "has_sequence"):
            assert name not in value


def assert_private(app, client, response, caplog, capfd, *, empty_field=False,
                   password=PASSWORD):
    html = response.get_data(as_text=True)
    output = capfd.readouterr()
    cookie = client.get_cookie(app.config["SESSION_COOKIE_NAME"])
    decoded = app.session_interface.get_signing_serializer(app).loads(cookie.value)
    with client.session_transaction() as state:
        assert "_flashes" not in state and "_flashes" not in decoded
        surfaces = (html, str(response.headers), repr(dict(state)), repr(decoded),
                    caplog.text, output.out, output.err)
    for surface in surfaces:
        assert_no_sensitive_data(surface, password)
    assert "Location" not in response.headers
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    csp = response.headers["Content-Security-Policy"]
    assert "form-action 'self'" in csp and "'unsafe-inline'" not in csp
    assert "connect-src 'self'" in csp
    if empty_field:
        field = search(r'<input\b[^>]*\bname="password"[^>]*>', html)
        assert field and 'type="password"' in field[0] and 'value=""' in field[0]


@pytest.mark.parametrize("mode, expected_status", [
    ("real", 200), ("controlled", 200),
    ("unavailable", 503), ("internal-error", 500),
])
def test_evaluations_leave_database_sessions_and_files_unchanged(
    app, user_client, monkeypatch, tmp_path, caplog, capfd, request,
    mode, expected_status,
):
    def snapshot():
        with engine.connect() as connection:
            return tuple(connection.connection.driver_connection.iterdump())

    with app.app_context():
        engine = db.engine
    assert set(inspect(engine).get_table_names()) == {"users", "auth_sessions"}
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(app, "instance_path", str(tmp_path))

    if mode == "controlled":
        service = request.getfixturevalue("fake_ai_service")
        levels = ("weak", "medium", "strong")
        service.side_effect = [
            {"strength": level, "recommendations": [
                "Utilisez un mot de passe unique pour chaque compte."
            ]} for level in levels
        ]
        cases = [(f"{PASSWORD}{level}", level) for level in levels]
    else:
        # Le vrai service est appelé ; seules les défaillances sont injectées.
        service = Mock(wraps=routes.evaluate_password)
        monkeypatch.setattr(routes, "evaluate_password", service)
        cases = [(PASSWORD, None)]
        if mode == "real":
            cases.append((f"{PASSWORD}42", None))
        elif mode == "unavailable":
            monkeypatch.setattr(services, "get_model_and_config", Mock(
                side_effect=EvaluationUnavailableError(f"Internal detail: {PASSWORD}")
            ))
        else:
            # Valider le modèle avant de provoquer une erreur d'inférence.
            services.get_model_and_config()
            failing_pipeline = Mock(
                side_effect=RuntimeError(f"Internal detail: {PASSWORD}")
            )
            monkeypatch.setattr(services, "_import_ai_pipeline", lambda: failing_pipeline)

    token = form_token(user_client)
    service.assert_not_called()
    original = snapshot()
    cookie_name = app.config["SESSION_COOKIE_NAME"]
    cookie_before = user_client.get_cookie(cookie_name).value
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with caplog.at_level("DEBUG"):
            for password, level in cases:
                response = user_client.post(URL, data={
                    "csrf_token": token, "password": password,
                })
                assert response.status_code == expected_status
                html = response.get_data(as_text=True)
                if expected_status == 200:
                    assert 'id="evaluation-result-title"' in html
                    if level is not None:
                        assert f"strength-label strength-{level}" in html
                    else:
                        assert sum(f"strength-label strength-{item}" in html
                                   for item in ("weak", "medium", "strong")) == 1
                else:
                    assert 'id="evaluation-result-title"' not in html
                    assert "Internal detail:" not in html
                    assert "Internal detail:" not in caplog.text
                assert_private(app, user_client, response, caplog, capfd,
                               empty_field=True, password=password)
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert [call.args[0] for call in service.call_args_list] == [
        password for password, _ in cases
    ]
    if mode == "internal-error":
        failing_pipeline.assert_called_once()
        assert failing_pipeline.call_args.args[0] == PASSWORD
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql, _ in statements)
    assert snapshot() == original
    assert user_client.get_cookie(cookie_name).value == cookie_before
    assert not list(tmp_path.iterdir())
    for password, _ in cases:
        assert_no_sensitive_data(repr(statements), password)
        assert_no_sensitive_data(repr(snapshot()), password)


@pytest.mark.parametrize("outcome, expected", [
    ("extra", 200), ("strength", 500), ("recommendation", 500), ("html", 500),
    ("type", 500), ("unavailable", 503), ("exception", 500), ("too-long", 400),
])
def test_only_approved_result_reaches_template(
    app, user_client, fake_ai_service, caplog, capfd, outcome, expected
):
    def evaluate(password):
        if outcome == "unavailable":
            raise EvaluationUnavailableError(password)
        if outcome == "exception":
            raise RuntimeError(f"Synthetic test exception: {password}")
        if outcome == "type":
            return [password]
        payload = {"strength": "medium", "recommendations": ["Privilégiez un mot de passe plus long."]}
        if outcome == "strength":
            payload["strength"] = password
        elif outcome == "recommendation":
            payload["recommendations"] = [password]
        elif outcome == "html":
            payload["recommendations"] = [f"<strong>{password}</strong>"]
        else:
            payload["debug"] = {"submitted": password}
        return payload

    def check_context(sender, template, context):
        assert template.name == "evaluation/index.html"
        field = context["form"].password
        assert field.data is None and field.raw_data is None
        allowed = {"strength": "medium", "recommendations": ["Privilégiez un mot de passe plus long."]}
        assert context["evaluation_result"] == (allowed if outcome == "extra" else None)

    service = fake_ai_service
    service.side_effect = evaluate
    token = form_token(user_client)
    password = PASSWORD.ljust(73, "x") if outcome == "too-long" else PASSWORD
    with template_rendered.connected_to(check_context, app), caplog.at_level("DEBUG"):
        response = user_client.post(URL, data={"csrf_token": token, "password": password})
    assert response.status_code == expected
    assert ("data-evaluation-result" in response.get_data(as_text=True)) == (outcome == "extra")
    if outcome == "too-long":
        service.assert_not_called()
    else:
        service.assert_called_once_with(password)
    assert_private(app, user_client, response, caplog, capfd,
                   empty_field=True, password=password)


@pytest.mark.parametrize("outcome, status", [
    ("get", 200), ("csrf-absent", 400), ("csrf-invalid", 400), ("oversized", 413), ("quota", 429),
])
def test_blocked_or_ignored_input_never_reaches_service(
    app, user_client, fake_ai_service, caplog, capfd, outcome, status
):
    token = form_token(user_client)
    service = fake_ai_service
    with caplog.at_level("DEBUG"):
        if outcome == "get":
            response = user_client.get(URL, query_string={"password": PASSWORD})
        else:
            data = {"password": PASSWORD, "csrf_token": token}
            if outcome == "csrf-absent":
                del data["csrf_token"]
            elif outcome == "csrf-invalid":
                data["csrf_token"] = "invalid-token"
            elif outcome == "oversized":
                data["password"] = PASSWORD.ljust(app.config["MAX_CONTENT_LENGTH"], "x")
            else:
                for _ in range(30):
                    warmup = user_client.post(URL, data={"password": "synthetic-quota", "csrf_token": token})
                    assert warmup.status_code == 200
                assert service.call_count == 30
                service.reset_mock()
            response = user_client.post(URL, data=data)
    assert response.status_code == status
    service.assert_not_called()
    submitted = data["password"] if outcome != "get" else PASSWORD
    assert_private(app, user_client, response, caplog, capfd,
                   empty_field=outcome == "get", password=submitted)


@pytest.mark.parametrize("identity", ["visitor", "pending", "disabled"])
def test_rbac_rejections_do_not_reveal_submission(
    app, client, user_client, make_user, fake_ai_service, caplog, capfd, identity
):
    if identity == "pending":
        client = user_client
        with client.session_transaction() as state:
            state["pending_user_id"] = state["_user_id"]
    elif identity == "disabled":
        client = app.test_client(user=make_user("disabled_privacy", active=False))
    with app.test_request_context():
        token = generate_csrf()
        seed = session["csrf_token"]
    with client.session_transaction() as state:
        state["csrf_token"] = seed
    service = fake_ai_service

    with caplog.at_level("DEBUG"):
        response = client.post(URL, data={"password": PASSWORD, "csrf_token": token})
    assert response.status_code == 401
    service.assert_not_called()
    assert_private(app, client, response, caplog, capfd)
