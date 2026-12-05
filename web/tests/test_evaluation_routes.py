from html import escape, unescape
from html.parser import HTMLParser
from logging import INFO
from re import findall
from unittest.mock import Mock

import pytest
from flask import render_template_string, session, template_rendered
from flask_wtf.csrf import generate_csrf
from werkzeug.datastructures import MultiDict

from app.modules.evaluation import routes
from app.modules.evaluation.forms import PasswordEvaluationForm
from app.modules.evaluation.services import EvaluationUnavailableError


URL = "/evaluation/"
RECOMMENDATIONS_TITLE = 'id="evaluation-recommendations-title"'
PREVIEW_NOTE = "Aperçu de test — aucune analyse réelle du mot de passe."


class EvaluationPage(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.tags = []
        self.feed(response.get_data(as_text=True))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def input(self, name):
        return next(
            attrs for tag, attrs in self.tags
            if tag == "input" and attrs.get("name") == name
        )




def _form_token(client):
    response = client.get(URL)
    assert response.status_code == 200
    assert RECOMMENDATIONS_TITLE not in response.get_data(as_text=True)
    return EvaluationPage(response).input("csrf_token")["value"]


def _recommendation_items(html):
    content = html.partition('<ul id="evaluation-recommendation-list"')[2].partition("</ul>")[0]
    return [unescape(item) for item in findall(r'<span class="evaluation-recommendation-text">(.*?)</span>', content)]


@pytest.mark.parametrize("data, error", [
    pytest.param({}, "Saisissez un mot de passe.", id="missing"),
    pytest.param({"password": ""}, "Saisissez un mot de passe.", id="empty"),
    pytest.param({"password": "x" * 73}, "La limite est de 72 caractères.", id="too-long"),
])
def test_form_rejects_invalid_input(app, data, error):
    with app.test_request_context(method="POST"):
        form = PasswordEvaluationForm(MultiDict({**data, "csrf_token": generate_csrf()}))

        assert not form.validate()
        assert form.errors == {"password": [error]}


@pytest.mark.parametrize("password", [
    pytest.param("x", id="one-character"),
    pytest.param("x" * 72, id="72-ascii-characters"),
    pytest.param("🔐" * 72, id="72-unicode-code-points"),
    pytest.param("  ", id="spaces-only"),
    pytest.param("  e\u0301🔐<&>  ", id="mixed-unicode-and-spaces"),
])
def test_form_preserves_valid_input(app, password):
    with app.test_request_context(method="POST"):
        form = PasswordEvaluationForm(MultiDict({
            "password": password, "csrf_token": generate_csrf(),
        }))

        assert form.validate(), form.errors
        assert form.password.data == password


@pytest.mark.parametrize("identity", ["anonymous", "pending-mfa", "disabled"])
def test_get_and_valid_csrf_post_require_full_authentication(
    app, client, user_client, make_user, fake_ai_service, identity
):
    if identity == "pending-mfa":
        client = user_client
        with client.session_transaction() as state:
            state["pending_user_id"] = state["_user_id"]
    elif identity == "disabled":
        client = app.test_client(user=make_user("disabled_evaluator", active=False))

    with app.test_request_context():
        token = generate_csrf()
        seed = session["csrf_token"]
    with client.session_transaction() as state:
        state["csrf_token"] = seed

    read = client.get(URL, query_string={"password": "Synthetic-URL-Marker"})
    assert read.status_code == 302
    assert read.headers["Location"] == "/auth/login"
    assert "Synthetic-URL-Marker" not in read.get_data(as_text=True)
    denied = client.post(URL, data={"csrf_token": token, "password": "Synthetic!7"})
    assert denied.status_code == 401
    assert "Location" not in denied.headers
    assert "Synthetic!7" not in denied.get_data(as_text=True)
    fake_ai_service.assert_not_called()


@pytest.mark.parametrize("client_fixture", ["user_client", "admin_client"])
def test_authorized_roles_can_load_form_and_submit(request, client_fixture, fake_ai_service):
    client = request.getfixturevalue(client_fixture)
    response = client.get(URL)
    assert response.status_code == 200
    fake_ai_service.assert_not_called()
    assert 'id="evaluation-result-title"' not in response.get_data(as_text=True)
    page = EvaluationPage(response)
    assert ("form", {"method": "post", "action": URL, "autocomplete": "off", "data-evaluation-form": None}) in page.tags
    field = page.input("password")
    assert field["type"] == "password"
    assert field["value"] == ""
    assert field["autocomplete"] == "off"
    assert field["aria-describedby"] == "password-help"
    assert "required" in field
    assert "maxlength" not in field
    toggle = next(attrs for tag, attrs in page.tags if tag == "button" and "data-password-toggle" in attrs)
    assert toggle["aria-controls"] == field["id"]
    assert toggle["aria-pressed"] == "false"
    assert toggle["type"] == "button"
    assert any(tag == "button" and attrs.get("type") == "submit" and "data-evaluation-submit" in attrs
               for tag, attrs in page.tags)
    csrf_field = page.input("csrf_token")
    assert csrf_field["type"] == "hidden"
    assert csrf_field["value"]

    response = client.post(URL, data={"csrf_token": csrf_field["value"], "password": "x"})
    assert response.status_code == 200
    assert "Résultat de l’évaluation" in response.get_data(as_text=True)
    fake_ai_service.assert_called_once_with("x")


@pytest.mark.parametrize("data", [{}, {"password": ""}], ids=["missing", "empty"])
def test_invalid_post_returns_field_error_without_evaluation(user_client, fake_ai_service, data):
    token = _form_token(user_client)
    response = user_client.post(URL, data={**data, "csrf_token": token})

    assert response.status_code == 400
    assert "Saisissez un mot de passe." in response.get_data(as_text=True)
    assert EvaluationPage(response).input("password")["aria-invalid"] == "true"
    fake_ai_service.assert_not_called()


@pytest.mark.parametrize("password", [
    pytest.param("x" * 72, id="72-ascii-characters"),
    pytest.param("🔐" * 72, id="72-unicode-code-points"),
    pytest.param("  e\u0301🔐<&>  ", id="mixed-unicode-and-spaces"),
])
def test_post_forwards_exact_password_and_keeps_result_in_template_context(
    app, user_client, fake_ai_service, password
):
    token = _form_token(user_client)
    rendered = []

    def record_template(sender, template, context):
        rendered.append((template.name, context["evaluation_result"]))
        assert context["form"].password.data is None
        assert context["form"].password.raw_data is None

    with template_rendered.connected_to(record_template, app):
        response = user_client.post(URL, data={"csrf_token": token, "password": password})

    assert response.status_code == 200
    fake_ai_service.assert_called_once_with(password)
    assert len(rendered) == 1
    template, result = rendered[0]
    assert template == "evaluation/index.html"
    assert result.keys() == {"strength", "recommendations"}
    assert result["strength"] == "medium"
    assert result["recommendations"]
    assert _recommendation_items(response.get_data(as_text=True)) == result["recommendations"]


@pytest.mark.parametrize("error_type, status, message", [
    pytest.param(
        EvaluationUnavailableError,
        503,
        "Le service d’évaluation est actuellement indisponible.",
        id="unavailable",
    ),
    pytest.param(
        RuntimeError,
        500,
        "Une erreur est survenue pendant l’évaluation.",
        id="internal-error",
    ),
])
def test_service_errors_are_generic_and_without_fallback(
    user_client, fake_ai_service, caplog,
    error_type, status, message
):
    password = "Synthetic-Private-Password!8"
    internal_detail = "Synthetic-Internal-Error-Detail"

    fake_ai_service.side_effect = error_type(
        f"{internal_detail}: {password}"
    )

    get_response = user_client.get(URL)
    get_html = get_response.get_data(as_text=True)

    assert get_response.status_code == 200
    assert "actuellement indisponible" not in get_html
    assert message not in get_html

    fake_ai_service.assert_not_called()

    token = EvaluationPage(get_response).input("csrf_token")["value"]

    with caplog.at_level("DEBUG"):
        response = user_client.post(
            URL,
            data={
                "csrf_token": token,
                "password": password,
            },
        )

    html = response.get_data(as_text=True)

    assert response.status_code == status
    assert message in html

    assert 'id="evaluation-result-title"' not in html
    assert RECOMMENDATIONS_TITLE not in html
    assert PREVIEW_NOTE not in html

    assert password not in html
    assert password not in caplog.text
    assert internal_detail not in html
    assert internal_detail not in caplog.text

    assert EvaluationPage(response).input("password")["value"] == ""
    assert response.headers["Cache-Control"] == "no-store"

    fake_ai_service.assert_called_once_with(password)

@pytest.mark.parametrize("outcome, status, message", [
    ("success", 200, "Résultat de l’évaluation"),
    ("invalid", 400, "La limite est de 72 caractères."),
    ("unavailable", 503, "Le service d’évaluation est actuellement indisponible."),
    ("unexpected", 500, "Une erreur est survenue pendant l’évaluation."),
])
def test_submitted_password_is_never_exposed(
    app, user_client, fake_ai_service, caplog, outcome, status, message
):
    marker = "Synthetic-Confidential-7f2c"
    password = f"  {marker}<&\"'🔐  "
    if outcome == "invalid":
        password += "x" * (73 - len(password))
    elif outcome == "unavailable":
        fake_ai_service.side_effect = EvaluationUnavailableError(password)
    elif outcome == "unexpected":
        fake_ai_service.side_effect = RuntimeError(password)

    token = _form_token(user_client)
    with caplog.at_level("DEBUG"):
        response = user_client.post(URL, data={"csrf_token": token, "password": password})

    html = response.get_data(as_text=True)
    assert response.status_code == status
    assert message in html
    assert ('id="evaluation-result-title"' in html) == (outcome == "success")
    assert ("data-evaluation-result" in html) == (outcome == "success")
    assert (RECOMMENDATIONS_TITLE in html) == (outcome == "success")
    assert PREVIEW_NOTE not in html
    assert "Les mots de passe soumis ne sont ni enregistrés ni journalisés." in html
    assert EvaluationPage(response).input("password")["value"] == ""
    assert password not in html and escape(password) not in html
    assert marker not in unescape(html)
    assert "Location" not in response.headers
    assert marker not in str(response.headers)
    assert marker not in caplog.text
    assert response.headers["Cache-Control"] == "no-store"

    cookie = user_client.get_cookie(app.config["SESSION_COOKIE_NAME"])
    cookie_data = app.session_interface.get_signing_serializer(app).loads(cookie.value)
    with user_client.session_transaction() as state:
        for stored in (state, cookie_data):
            assert "_flashes" not in stored
            assert "evaluation_result" not in stored
            assert marker not in repr(stored)

    if outcome == "invalid":
        fake_ai_service.assert_not_called()
    else:
        fake_ai_service.assert_called_once_with(password)


@pytest.mark.parametrize("token, reason", [
    (None, "The CSRF token is missing."),
    ("invalid-token", "The CSRF token is invalid."),
])
def test_post_rejects_missing_or_invalid_csrf(user_client, fake_ai_service, caplog, token, reason):
    _form_token(user_client)
    data = {"password": "Synthetic-CSRF!7"}
    if token is not None:
        data["csrf_token"] = token

    with caplog.at_level("INFO", logger="flask_wtf.csrf"):
        response = user_client.post(URL, data=data)

    assert response.status_code == 400
    assert ("flask_wtf.csrf", INFO, reason) in caplog.record_tuples
    assert "Requête invalide." in response.get_data(as_text=True)
    fake_ai_service.assert_not_called()


def test_post_quota_is_enforced_per_ip_and_does_not_count_get(user_client, fake_ai_service):
    token = _form_token(user_client)
    data = {"csrf_token": token, "password": "Synthetic-Rate-Limit!7"}

    for _ in range(30):
        response = user_client.post(URL, data=data)
        assert response.status_code == 200

    assert response.headers["X-RateLimit-Limit"] == "30"
    assert response.headers["X-RateLimit-Remaining"] == "0"
    blocked = user_client.post(URL, data=data)
    assert blocked.status_code == 429
    assert "Trop de tentatives." in blocked.get_data(as_text=True)
    assert "Retry-After" in blocked.headers
    assert user_client.get(URL).status_code == 200
    assert fake_ai_service.call_count == 30

    other_ip = user_client.post(URL, data=data, environ_overrides={"REMOTE_ADDR": "192.0.2.10"})
    assert other_ip.status_code == 200
    assert fake_ai_service.call_count == 31


def test_oversized_post_returns_413_before_evaluation(app, user_client, fake_ai_service):
    assert app.config["MAX_CONTENT_LENGTH"] == 16 * 1024
    response = user_client.post(URL, data={
        "csrf_token": _form_token(user_client), "password": "x" * (16 * 1024),
    })

    assert response.status_code == 413
    assert "Requête trop volumineuse." in response.get_data(as_text=True)
    assert response.headers["Cache-Control"] == "no-store"
    fake_ai_service.assert_not_called()


def test_evaluation_page_uses_local_assets_and_common_security_headers(user_client, fake_ai_service):
    response = user_client.get(URL)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    policy = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy and "form-action 'self'" in policy
    assert "'unsafe-inline'" not in policy

    page = EvaluationPage(response)
    assert [attrs["src"] for tag, attrs in page.tags if tag == "script"] == [
        "/static/js/main.js", "/static/js/evaluation.js",
    ]
    assert all(attrs["href"].startswith("/static/") for tag, attrs in page.tags if tag == "link")
    assert any(
        attrs.get("href") == "/static/css/evaluation.css" for tag, attrs in page.tags if tag == "link"
    )
    assert not any(
        tag == "style" or "style" in attrs or any(key.startswith("on") for key in attrs)
        for tag, attrs in page.tags
    )
    fake_ai_service.assert_not_called()


@pytest.mark.parametrize("strength, label, segments", [
    ("weak", "Faible", 1),
    ("medium", "Moyen", 2),
    ("strong", "Fort", 3),
])
def test_strength_result_display(
    user_client, fake_ai_service, strength, label, segments
):
    expected_recommendations = [
        "Privilégiez un mot de passe plus long.",
        "Utilisez un mot de passe unique pour chaque compte.",
    ]

    fake_ai_service.return_value = {
        "strength": strength,
        "recommendations": expected_recommendations,
    }

    response = user_client.post(URL, data={
        "csrf_token": _form_token(user_client),
        "password": "x",
    })

    assert response.status_code == 200
    fake_ai_service.assert_called_once_with("x")

    html = response.get_data(as_text=True)

    assert f'<strong class="strength-label strength-{strength}">{label}</strong>' in html
    assert PREVIEW_NOTE not in html
    assert "Une estimation de robustesse ne garantit pas la sécurité du mot de passe." in html
    assert _recommendation_items(html) == expected_recommendations
    assert html.index('id="evaluation-result-title"') < html.index(RECOMMENDATIONS_TITLE)

    page = EvaluationPage(response)

    assert any(
        tag == "section"
        and attrs.get("aria-labelledby") == "evaluation-recommendations-title"
        for tag, attrs in page.tags
    )

    assert any(
        attrs.get("aria-labelledby") == "evaluation-result-title"
        for tag, attrs in page.tags
        if tag == "section"
    )

    assert (
        "h2",
        {"id": "evaluation-result-title", "tabindex": "-1"}
    ) in page.tags

    assert (
        "div",
        {"class": "strength-meter", "aria-hidden": "true"}
    ) in page.tags

    assert (
        "ul",
        {"id": "evaluation-recommendation-list", "role": "list"}
    ) in page.tags

    assert html.count("evaluation-icons.svg#check") == len(
        expected_recommendations
    )

    expected_segments = [
        f"strength-segment strength-segment-active strength-{strength}"
    ] * segments

    expected_segments += ["strength-segment"] * (3 - segments)

    assert [
        attrs["class"]
        for tag, attrs in page.tags
        if tag == "span"
        and "strength-segment" in attrs.get("class", "").split()
    ] == expected_segments

def test_strength_result_is_specific_to_current_submission(
    user_client, fake_ai_service
):
    token = _form_token(user_client)

    weak_result = {
        "strength": "weak",
        "recommendations": [
            "Privilégiez un mot de passe plus long.",
        ],
    }

    strong_result = {
        "strength": "strong",
        "recommendations": [
            "Utilisez un mot de passe unique pour chaque compte.",
        ],
    }

    fake_ai_service.side_effect = [
        weak_result,
        strong_result,
    ]

    for password, expected, previous in (
        ("SyntheticWeak", weak_result, "strong"),
        ("SyntheticStrong!42", strong_result, "weak"),
    ):
        response = user_client.post(URL, data={
            "csrf_token": token,
            "password": password,
        })

        assert response.status_code == 200

        html = response.get_data(as_text=True)
        strength = expected["strength"]

        assert f"strength-label strength-{strength}" in html
        assert f"strength-label strength-{previous}" not in html

        assert _recommendation_items(html) == expected["recommendations"]

    invalid = user_client.post(URL, data={
        "csrf_token": token,
        "password": "",
    })

    assert invalid.status_code == 400
    assert 'id="evaluation-result-title"' not in invalid.get_data(as_text=True)
    assert RECOMMENDATIONS_TITLE not in invalid.get_data(as_text=True)

    assert 'id="evaluation-result-title"' not in (
        user_client.get(URL).get_data(as_text=True)
    )

    assert fake_ai_service.call_count == 2

    assert [
        call.args[0]
        for call in fake_ai_service.call_args_list
    ] == ["SyntheticWeak", "SyntheticStrong!42"]

@pytest.mark.parametrize("result", [
    pytest.param(None, id="missing-result"),
    pytest.param(["medium"], id="not-a-dict"),
    pytest.param({"recommendations": []}, id="missing-strength"),
    pytest.param({"strength": ["medium"], "recommendations": []}, id="non-text-strength"),
    pytest.param({"strength": '<script>Synthetic-Invalid-Strength</script>', "recommendations": []}, id="unknown-html-strength"),
    pytest.param({"strength": "medium"}, id="missing-recommendations"),
    pytest.param({"strength": "medium", "recommendations": [False]}, id="non-text-recommendation"),
])
def test_malformed_service_result_is_rejected(app, user_client, fake_ai_service, caplog, result):
    token = _form_token(user_client)
    password = "Synthetic-Private-Submission<&>"
    fake_ai_service.return_value = result
    rendered = []

    def record_result(sender, template, context):
        rendered.append(context["evaluation_result"])

    with template_rendered.connected_to(record_result, app), caplog.at_level("DEBUG"):
        response = user_client.post(URL, data={"csrf_token": token, "password": password})

    assert response.status_code == 500
    assert response.headers["Cache-Control"] == "no-store"
    assert rendered == [None]
    html = response.get_data(as_text=True)
    assert "Une erreur est survenue pendant l’évaluation." in html
    assert 'id="evaluation-result-title"' not in html
    assert RECOMMENDATIONS_TITLE not in html
    assert password not in unescape(html)
    assert "Synthetic-Invalid-Strength" not in html + caplog.text
    assert password not in caplog.text
    assert EvaluationPage(response).input("password")["value"] == ""
    fake_ai_service.assert_called_once_with(password)


def test_successful_evaluation_has_no_simulation_notice(
    user_client, fake_ai_service
):
    fake_ai_service.return_value = {
        "strength": "medium",
        "recommendations": [],
    }

    response = user_client.post(
        URL,
        data={
            "csrf_token": _form_token(user_client),
            "password": "x",
        },
    )

    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert "Résultat de l’évaluation" in html
    assert PREVIEW_NOTE not in html
    assert "actuellement indisponible" not in html
    assert "Aucune recommandation supplémentaire n’est disponible pour cette évaluation." in html

    fake_ai_service.assert_called_once_with("x")

@pytest.mark.parametrize("count", [0, 1], ids=["empty", "single"])
def test_recommendation_list_supports_empty_and_single_result(
    user_client, fake_ai_service, count
):
    recommendations = [
        "Privilégiez un mot de passe plus long.",
    ][:count]

    fake_ai_service.return_value = {
        "strength": "medium",
        "recommendations": recommendations,
    }

    response = user_client.post(URL, data={
        "csrf_token": _form_token(user_client),
        "password": "x",
    })

    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert RECOMMENDATIONS_TITLE in html
    assert _recommendation_items(html) == recommendations

    assert (
        'id="evaluation-recommendation-list"' in html
    ) == bool(count)

    assert (
        "Aucune recommandation supplémentaire n’est disponible" in html
    ) == (count == 0)

    fake_ai_service.assert_called_once_with("x")

@pytest.mark.parametrize("advice", [
    pytest.param("Synthetic-Outside-Catalog", id="unknown"),
    pytest.param("Conseil : Synthetic-Recommendation-Marker<&>", id="echoed-password"),
    pytest.param("<script>Synthetic-Unsafe-Advice</script>", id="html"),
])
def test_unapproved_recommendations_are_not_exposed(app, user_client, fake_ai_service, caplog, advice):
    password = "Synthetic-Recommendation-Marker<&>"
    token = _form_token(user_client)
    cookie_name = app.config["SESSION_COOKIE_NAME"]
    cookie_before = user_client.get_cookie(cookie_name).value
    fake_ai_service.return_value = {"strength": "medium", "recommendations": [advice]}

    with caplog.at_level("DEBUG"):
        response = user_client.post(URL, data={"csrf_token": token, "password": password})

    html = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "Une erreur est survenue pendant l’évaluation." in html
    assert 'id="evaluation-result-title"' not in html
    assert RECOMMENDATIONS_TITLE not in html
    assert EvaluationPage(response).input("password")["value"] == ""
    assert response.headers["Cache-Control"] == "no-store"
    assert "Location" not in response.headers
    cookie_after = user_client.get_cookie(cookie_name).value
    assert cookie_after == cookie_before
    stored = app.session_interface.get_signing_serializer(app).loads(cookie_after)
    for sensitive in (advice, password):
        assert sensitive not in unescape(html)
        assert sensitive not in caplog.text
        assert sensitive not in repr(stored)


def test_recommendation_macro_uses_jinja_autoescaping(app):
    advice = "<strong>Synthetic-Escaping-Example</strong> & texte"
    with app.test_request_context():
        html = render_template_string(
            '{% from "evaluation/_recommendations.html" import render_recommendations %}'
            '{{ render_recommendations(advice) }}',
            advice=[advice],
        )

    assert escape(advice) in html
    assert advice not in html


def test_initial_evaluation_renders_accessible_controls_and_local_assets(user_client, fake_ai_service):
    response = user_client.get(URL)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    page = EvaluationPage(response)
    assert ("p", {"id": "password-help", "class": "visually-hidden"}) in page.tags
    assert ("span", {"data-evaluation-loading": None, "hidden": None}) in page.tags
    assert "Évaluer la robustesse" in html and "Évaluation en cours…" in html
    assert "evaluation-icons.svg#lock" in html
    assert html.index("Les mots de passe soumis") < html.index("Évaluer la robustesse")
    assert PREVIEW_NOTE not in html
    assert "actuellement indisponible" not in html
    fake_ai_service.assert_not_called()
    assert "data-evaluation-result" not in html
    assert b"/static/js/evaluation.js" not in user_client.get("/").data
    assert user_client.get("/static/js/evaluation.js").status_code == 200
    assert user_client.get("/static/images/evaluation-icons.svg").status_code == 200

def test_real_ai_results_match_reference_cases(
    user_client, ai_reference_cases, monkeypatch
):
    display = {
        0: ("Faible", "strength-weak", 1),
        1: ("Moyen", "strength-medium", 2),
        2: ("Fort", "strength-strong", 3),
    }

    real_service = Mock(wraps=routes.evaluate_password)
    monkeypatch.setattr(routes, "evaluate_password", real_service)

    assert len(ai_reference_cases) == 15

    token = _form_token(user_client)

    for case in ai_reference_cases:
        real_service.reset_mock()

        password = case["password"]
        expected = case["expected"]
        label, tone, segments = display[expected["classe"]]

        response = user_client.post(
            URL,
            data={
                "csrf_token": token,
                "password": password,
            },
        )

        html = response.get_data(as_text=True)

        assert response.status_code == 200, case["id"]

        assert (
            f'<strong class="strength-label {tone}">{label}</strong>'
            in html
        ), case["id"]

        assert html.count(
            f"strength-segment-active {tone}"
        ) == segments, case["id"]

        assert (
            _recommendation_items(html)
            == expected["recommandations"]
        ), case["id"]

        assert EvaluationPage(response).input("password")["value"] == ""

        assert PREVIEW_NOTE not in html
        assert "actuellement indisponible" not in html

        real_service.assert_called_once_with(password)


@pytest.mark.parametrize("password", [
    pytest.param("x" * 73, id="73-ascii-characters"),
    pytest.param("🔐" * 73, id="73-unicode-characters"),
])
def test_ai_evaluation_rejects_oversized_password(
    user_client, fake_ai_service, password
):
    response = user_client.post(
        URL,
        data={
            "csrf_token": _form_token(user_client),
            "password": password,
        },
    )

    html = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "La limite est de 72 caractères." in html
    assert 'id="evaluation-result-title"' not in html
    assert EvaluationPage(response).input("password")["value"] == ""

    fake_ai_service.assert_not_called()