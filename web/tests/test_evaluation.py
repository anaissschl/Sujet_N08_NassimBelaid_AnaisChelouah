from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from flask import session

from app import create_app
from app.extensions import db
from app.modules.evaluation import services
from app.modules.evaluation.services import (
    EvaluationUnavailableError,
    evaluate_password,
    is_evaluation_simulated,
)


@pytest.fixture
def evaluation_app(monkeypatch):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    for key in ("SECULOG_ENV", "EVALUATION_MOCK_ENABLED", "EVALUATION_MOCK_SCENARIO"):
        monkeypatch.delenv(key, raising=False)

    def build_app(**settings):
        return create_app({
            "SECRET_KEY": "synthetic-evaluation-test-key",
            "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SESSION_COOKIE_SECURE": True,
            "RATELIMIT_STORAGE_URI": "memory://",
            **settings,
        })

    return build_app


@pytest.mark.parametrize("scenario", ["weak", "medium", "strong"])
def test_development_returns_configured_result(evaluation_app, monkeypatch, scenario):
    monkeypatch.setenv("SECULOG_ENV", "development")
    monkeypatch.setenv("EVALUATION_MOCK_ENABLED", "true")
    monkeypatch.setenv("EVALUATION_MOCK_SCENARIO", scenario)
    application = evaluation_app(DEBUG=False)

    with application.app_context():
        assert is_evaluation_simulated()
        result = evaluate_password("Synthetic-Development-Example!7")

    assert isinstance(result, dict)
    assert result.keys() == {"strength", "recommendations"}
    assert result["strength"] == scenario
    assert isinstance(result["recommendations"], list)
    assert result["recommendations"]
    assert all(isinstance(item, str) for item in result["recommendations"])


def test_test_profile_accepts_explicit_flask_configuration(evaluation_app, monkeypatch):
    monkeypatch.setenv("EVALUATION_MOCK_ENABLED", "false")
    application = evaluation_app(
        TESTING=True, SECULOG_ENV="test", EVALUATION_MOCK_ENABLED=True,
        EVALUATION_MOCK_SCENARIO="strong",
    )

    with application.app_context():
        assert is_evaluation_simulated()
        assert evaluate_password("Synthetic-Test-Profile!8")["strength"] == "strong"


def test_production_defaults_make_evaluation_unavailable(evaluation_app):
    application = evaluation_app()
    assert not application.testing

    with application.app_context():
        assert not is_evaluation_simulated()
        with pytest.raises(EvaluationUnavailableError, match="production"):
            evaluate_password("Synthetic-Default-Profile!8")


@pytest.mark.parametrize("environment, debug", [
    pytest.param(None, False, id="default-profile"),
    pytest.param("production", False, id="explicit-profile"),
    pytest.param("production", True, id="debug-on"),
])
def test_production_rejects_accidental_environment_activation(
    evaluation_app, monkeypatch, environment, debug
):
    if environment is not None:
        monkeypatch.setenv("SECULOG_ENV", environment)
    monkeypatch.setenv("EVALUATION_MOCK_ENABLED", "true")
    application = evaluation_app(DEBUG=debug)
    assert not application.testing

    with application.app_context():
        assert not is_evaluation_simulated()
        with pytest.raises(EvaluationUnavailableError, match="production"):
            evaluate_password("Synthetic-Production-Profile!5")


@pytest.mark.parametrize("value", [None, "false", "0"], ids=["unset", "false", "zero"])
def test_development_requires_explicit_activation(evaluation_app, monkeypatch, value):
    monkeypatch.setenv("SECULOG_ENV", "development")
    if value is not None:
        monkeypatch.setenv("EVALUATION_MOCK_ENABLED", value)

    with evaluation_app().app_context():
        assert not is_evaluation_simulated()
        with pytest.raises(EvaluationUnavailableError, match="désactivé"):
            evaluate_password("Synthetic-Disabled-Example!6")


def test_environment_one_enables_default_medium_scenario(evaluation_app, monkeypatch):
    monkeypatch.setenv("SECULOG_ENV", "development")
    monkeypatch.setenv("EVALUATION_MOCK_ENABLED", "1")

    with evaluation_app().app_context():
        assert evaluate_password("Synthetic-Default-Scenario!1")["strength"] == "medium"


@pytest.mark.parametrize("settings, message", [
    pytest.param({"SECULOG_ENV": "staging"}, "environnement", id="unknown-environment"),
    pytest.param({"SECULOG_ENV": "test"}, "application Flask de test", id="outside-testing"),
    pytest.param({"EVALUATION_MOCK_ENABLED": "maybe"}, "activation", id="invalid-boolean"),
    pytest.param({"EVALUATION_MOCK_SCENARIO": "unknown"}, "scénario", id="unknown-scenario"),
    pytest.param({"EVALUATION_MOCK_SCENARIO": []}, "scénario", id="non-text-scenario"),
])
def test_invalid_configuration_fails_explicitly(evaluation_app, settings, message):
    config = {"SECULOG_ENV": "development", "EVALUATION_MOCK_ENABLED": True}
    config.update(settings)

    with evaluation_app(**config).app_context():
        assert not is_evaluation_simulated()
        with pytest.raises(EvaluationUnavailableError, match=message):
            evaluate_password("Synthetic-Invalid-Config!2")


def test_empty_recommendations_follow_the_same_contract(evaluation_app, monkeypatch):
    monkeypatch.setattr(services, "_MOCK_RECOMMENDATIONS", {"medium": ()})
    application = evaluation_app(SECULOG_ENV="development", EVALUATION_MOCK_ENABLED=True)

    with application.app_context():
        assert evaluate_password("Synthetic-Empty-Recommendations!3") == {
            "strength": "medium", "recommendations": [],
        }


def test_approved_recommendations_follow_the_scenario_catalog(evaluation_app):
    application = evaluation_app(SECULOG_ENV="development", EVALUATION_MOCK_ENABLED=True)

    with application.app_context():
        result = evaluate_password("Synthetic-Catalog-Example!5")

    strength = result["strength"]
    approved = result["recommendations"]
    assert services.recommendations_are_approved(strength, approved)
    assert services.recommendations_are_approved(strength, approved[:1])
    assert services.recommendations_are_approved(strength, [])
    assert not services.recommendations_are_approved("strong", approved)
    assert not services.recommendations_are_approved(strength, tuple(approved))
    assert not services.recommendations_are_approved(strength, [False])
    assert not services.recommendations_are_approved(strength, ["Synthetic-Unknown-Advice"])


def test_evaluation_without_an_app_context_is_unavailable():
    assert not is_evaluation_simulated()
    with pytest.raises(EvaluationUnavailableError, match="contexte"):
        evaluate_password("Synthetic-No-App-Context!4")


def test_same_scenario_ignores_password_content(evaluation_app):
    application = evaluation_app(
        SECULOG_ENV="development", EVALUATION_MOCK_ENABLED=True,
        EVALUATION_MOCK_SCENARIO="strong",
    )

    with application.app_context():
        assert evaluate_password("a") == evaluate_password("Synthetic-Longer-Example-!32")


def test_changing_returned_result_does_not_change_later_results(evaluation_app):
    application = evaluation_app(SECULOG_ENV="development", EVALUATION_MOCK_ENABLED=True)

    with application.app_context():
        result = evaluate_password("Synthetic-Mutation-Example!6")
        original_recommendations = result["recommendations"].copy()
        result["strength"] = "weak"
        result["recommendations"].clear()

        assert evaluate_password("Synthetic-Mutation-Example!6") == {
            "strength": "medium", "recommendations": original_recommendations,
        }


@pytest.mark.parametrize("enabled", [True, False], ids=["success", "unavailable"])
def test_password_is_absent_from_output_logs_and_session(evaluation_app, caplog, enabled):
    application = evaluation_app(SECULOG_ENV="development", EVALUATION_MOCK_ENABLED=enabled)
    password = f"Synthetic-Privacy-Marker-{uuid4()}"

    with application.test_request_context(), caplog.at_level("DEBUG"):
        if enabled:
            assert password not in repr(evaluate_password(password))
        else:
            with pytest.raises(EvaluationUnavailableError) as error:
                evaluate_password(password)
            assert password not in str(error.value)
        assert not session

    assert password not in caplog.text


def test_mock_evaluation_does_not_access_sqlite(evaluation_app, monkeypatch):
    application = evaluation_app(SECULOG_ENV="development", EVALUATION_MOCK_ENABLED=True)

    def reject_database_connection():
        pytest.fail("The evaluation service must not obtain a database connection.")

    with application.app_context():
        monkeypatch.setattr(db.engine.pool, "connect", reject_database_connection)
        assert evaluate_password("Synthetic-SQL-Isolation!3")["strength"] == "medium"
