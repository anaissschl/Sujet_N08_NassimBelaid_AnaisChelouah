"""Tests du service réel et de ses contrats de sécurité."""

import json
import traceback
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import session

from app.extensions import db
from app.modules.evaluation import services
from app.modules.evaluation.contracts import (
    APPROVED_RECOMMENDATIONS,
    CLASS_TO_STRENGTH,
    recommendations_are_approved,
)
from app.modules.evaluation.services import (
    EvaluationUnavailableError,
    evaluate_password,
)


@pytest.fixture
def isolated_ai_artifacts(monkeypatch):
    """Isole les tests unitaires du chargement et du cache du vrai modèle.

    La configuration est lue depuis le JSON original ; le modèle est une
    sentinelle. Les tests qui utilisent cette fixture remplacent aussi le
    pipeline, et ne déclenchent donc aucune désérialisation Joblib.
    """
    root = Path(__file__).resolve().parents[2]
    config = json.loads(
        (root / "ai" / "models" / "model_config.json").read_text(
            encoding="utf-8"
        )
    )
    model = object()
    loader = Mock(return_value=(model, config))
    monkeypatch.setattr(services, "get_model_and_config", loader)
    return model, config


def test_real_service_matches_all_reference_cases(ai_reference_cases):
    """Le vrai service reproduit les résultats du pipeline original."""
    assert len(ai_reference_cases) == 15

    for case in ai_reference_cases:
        expected = case["expected"]
        result = evaluate_password(case["password"])
        assert result == {
            "strength": CLASS_TO_STRENGTH[expected["classe"]],
            "recommendations": expected["recommandations"],
        }, case["id"]


@pytest.mark.parametrize("password", [
    pytest.param(None, id="none"),
    pytest.param(123456, id="integer"),
    pytest.param(b"synthetic", id="bytes"),
    pytest.param([], id="list"),
    pytest.param("", id="empty"),
    pytest.param("x" * 73, id="too-long"),
    pytest.param("🔐" * 73, id="unicode-too-long"),
])
def test_invalid_password_is_rejected_before_loading(monkeypatch, password):
    loader = Mock()
    monkeypatch.setattr(services, "get_model_and_config", loader)
    with pytest.raises(ValueError):
        evaluate_password(password)
    loader.assert_not_called()


@pytest.mark.parametrize("password", [
    pytest.param("  ", id="spaces-only"),
    pytest.param("  e\u0301🔐<&>  ", id="unicode-and-spaces"),
    pytest.param("🔐" * 72, id="72-unicode-characters"),
])
def test_password_is_forwarded_without_transformation(monkeypatch, password):
    model, config = services.get_model_and_config()
    original_pipeline = services._import_ai_pipeline()
    spy = Mock(wraps=original_pipeline)
    monkeypatch.setattr(
        services, "get_model_and_config", Mock(return_value=(model, config))
    )
    monkeypatch.setattr(services, "_import_ai_pipeline", lambda: spy)

    result = evaluate_password(password)

    spy.assert_called_once_with(
        password,
        modele=model,
        colonnes=config["features"],
        seuil=config["threshold_strong"],
        avec_controle=config["use_safety_control"],
    )
    assert result.keys() == {"strength", "recommendations"}


@pytest.mark.parametrize("environment", ["development", "test", "production"])
def test_old_mock_settings_do_not_change_real_inference(
    app, monkeypatch, ai_reference_cases, environment
):
    monkeypatch.setenv("SECULOG_ENV", environment)
    monkeypatch.setenv("EVALUATION_MOCK_ENABLED", "true")
    monkeypatch.setenv("EVALUATION_MOCK_SCENARIO", "strong")
    app.config.update(
        SECULOG_ENV=environment,
        EVALUATION_MOCK_ENABLED=True,
        EVALUATION_MOCK_SCENARIO="strong",
    )

    # Choisir une référence faible afin qu'un ancien scénario fort soit détecté.
    case = next(c for c in ai_reference_cases if c["expected"]["classe"] == 0)
    expected = case["expected"]
    with app.app_context():
        result = evaluate_password(case["password"])
        assert services.is_evaluation_simulated() is False
    assert result == {
        "strength": CLASS_TO_STRENGTH[expected["classe"]],
        "recommendations": expected["recommandations"],
    }


def test_returned_result_is_independent(ai_reference_cases):
    case = ai_reference_cases[0]
    result = evaluate_password(case["password"])
    expected = {
        "strength": result["strength"],
        "recommendations": result["recommendations"].copy(),
    }
    result["strength"] = "invalid"
    result["recommendations"].clear()
    assert evaluate_password(case["password"]) == expected


@pytest.mark.parametrize("strength", ["weak", "medium", "strong"])
def test_service_uses_the_shared_recommendation_catalog(strength):
    assert services.recommendations_are_approved is recommendations_are_approved
    assert services.recommendations_are_approved(
        strength, sorted(APPROVED_RECOMMENDATIONS)
    )
    assert services.recommendations_are_approved(strength, [])
    assert not services.recommendations_are_approved(
        strength, ["Synthetic-Unapproved-Recommendation"]
    )


@pytest.mark.parametrize("unavailable", [False, True])
def test_password_is_absent_from_output_logs_and_session(
    app, monkeypatch, caplog, capfd, unavailable
):
    password = f"Synthetic-Privacy-Marker-{uuid4()}"
    if unavailable:
        monkeypatch.setattr(
            services, "get_model_and_config",
            Mock(side_effect=EvaluationUnavailableError("Le modèle IA est indisponible.")),
        )
    with app.test_request_context(), caplog.at_level("DEBUG"):
        if unavailable:
            with pytest.raises(EvaluationUnavailableError) as error:
                evaluate_password(password)
            assert password not in str(error.value)
        else:
            result = evaluate_password(password)
            assert password not in repr(result)
        assert not session
    captured = capfd.readouterr()
    assert password not in caplog.text
    assert password not in captured.out
    assert password not in captured.err


def test_real_evaluation_does_not_access_sqlite(app, monkeypatch):
    def reject_database_connection(*args, **kwargs):
        pytest.fail("Evaluation must not obtain a database connection.")

    with app.app_context():
        monkeypatch.setattr(db.engine.pool, "connect", reject_database_connection)
        result = evaluate_password("Synthetic-SQL-Isolation!3")
        assert result["strength"] in ("weak", "medium", "strong")


@pytest.mark.parametrize("classe, niveau, strength", [
    (0, "Faible", "weak"),
    (1, "Moyen", "medium"),
    (2, "Fort", "strong"),
])
def test_adapter_preserves_all_approved_recommendations(
    isolated_ai_artifacts, classe, niveau, strength
):
    _, config = isolated_ai_artifacts
    recommendations = sorted(APPROVED_RECOMMENDATIONS)
    result = {
        "classe": classe,
        "niveau": niveau,
        "recommandations": recommendations,
    }
    adapted = services._adapt_ai_result(result, config)
    assert adapted == {"strength": strength, "recommendations": recommendations}
    assert adapted["recommendations"] is not recommendations


_APPROVED_TEXT = "Privilégiez un mot de passe plus long."


@pytest.mark.parametrize("invalid_result", [
    pytest.param(None, id="none-result"),
    pytest.param([], id="list-result"),
    pytest.param({}, id="empty-result"),
    pytest.param({"classe": 1, "niveau": "Moyen"}, id="missing-recommendations"),
    pytest.param({"classe": 3, "niveau": "Fort", "recommandations": [_APPROVED_TEXT]}, id="unknown-class"),
    pytest.param({"classe": "1", "niveau": "Moyen", "recommandations": [_APPROVED_TEXT]}, id="string-class"),
    pytest.param({"classe": True, "niveau": "Moyen", "recommandations": [_APPROVED_TEXT]}, id="boolean-class"),
    pytest.param({"classe": 2, "niveau": "Faible", "recommandations": [_APPROVED_TEXT]}, id="inconsistent-level"),
    pytest.param({"classe": 1, "niveau": None, "recommandations": [_APPROVED_TEXT]}, id="invalid-level-type"),
    pytest.param({"classe": 1, "niveau": "Moyen", "recommandations": []}, id="empty-recommendations"),
    pytest.param({"classe": 1, "niveau": "Moyen", "recommandations": None}, id="null-recommendations"),
    pytest.param({"classe": 1, "niveau": "Moyen", "recommandations": _APPROVED_TEXT}, id="string-recommendations"),
    pytest.param({"classe": 1, "niveau": "Moyen", "recommandations": [123]}, id="non-text-recommendation"),
    pytest.param({"classe": 1, "niveau": "Moyen", "recommandations": ["Recommandation non autorisée."]}, id="unapproved-recommendation"),
    pytest.param({"classe": 1, "niveau": "Moyen", "recommandations": ["<script>alert('synthetic')</script>"]}, id="html-injection-recommendation"),
    pytest.param({"classe": 1, "niveau": "Moyen", "recommandations": [_APPROVED_TEXT], "password": "Synthetic-Private-Marker"}, id="unexpected-sensitive-field"),
])
def test_service_rejects_malformed_ai_output(
    monkeypatch, isolated_ai_artifacts, invalid_result
):
    pipeline = Mock(return_value=invalid_result)
    monkeypatch.setattr(services, "_import_ai_pipeline", lambda: pipeline)

    with pytest.raises(RuntimeError) as error:
        evaluate_password("Synthetic!42")

    pipeline.assert_called_once()
    assert type(error.value) is RuntimeError
    assert str(error.value) == "Une erreur interne est survenue pendant l'évaluation."


def test_loader_unavailability_remains_a_distinct_error(monkeypatch, caplog, capfd):
    password = "Synthetic-Private-Loader!42"
    loader = Mock(side_effect=EvaluationUnavailableError(f"Sensitive detail: {password}"))
    pipeline_import = Mock()
    monkeypatch.setattr(services, "get_model_and_config", loader)
    monkeypatch.setattr(services, "_import_ai_pipeline", pipeline_import)

    with caplog.at_level("DEBUG"):
        with pytest.raises(EvaluationUnavailableError) as error:
            evaluate_password(password)

    assert type(error.value) is EvaluationUnavailableError
    assert str(error.value) == "Le service d'évaluation est actuellement indisponible."
    assert error.value.__context__ is None
    assert error.value.__cause__ is None
    pipeline_import.assert_not_called()
    captured = capfd.readouterr()
    assert password not in str(error.value)
    assert password not in caplog.text
    assert password not in captured.out
    assert password not in captured.err


def test_unexpected_loader_error_is_generic(monkeypatch):
    password = "Synthetic-Loader-Error!42"
    monkeypatch.setattr(
        services, "get_model_and_config", Mock(side_effect=RuntimeError(password))
    )
    with pytest.raises(RuntimeError) as error:
        evaluate_password(password)
    assert type(error.value) is RuntimeError
    assert str(error.value) == "Une erreur interne est survenue pendant l'évaluation."
    assert password not in str(error.value)
    assert error.value.__context__ is None


@pytest.mark.parametrize("exception_type", [
    RuntimeError,
    ValueError,
    TypeError,
    EvaluationUnavailableError,
])
def test_prediction_errors_are_generic_and_confidential(
    monkeypatch, caplog, capfd, isolated_ai_artifacts, exception_type
):
    password = "Synthetic-Private-Inference!42"
    pipeline = Mock(side_effect=exception_type(f"Prediction failed for {password}"))
    monkeypatch.setattr(services, "_import_ai_pipeline", lambda: pipeline)

    with caplog.at_level("DEBUG"):
        with pytest.raises(RuntimeError) as error:
            evaluate_password(password)

    pipeline.assert_called_once()
    assert type(error.value) is RuntimeError
    assert str(error.value) == "Une erreur interne est survenue pendant l'évaluation."
    assert error.value.__context__ is None
    assert error.value.__cause__ is None

    formatted_error = "".join(traceback.format_exception(
        type(error.value), error.value, error.value.__traceback__
    ))
    captured = capfd.readouterr()
    assert password not in formatted_error
    assert password not in caplog.text
    assert password not in captured.out
    assert password not in captured.err


def test_recommendation_containing_password_is_rejected(
    monkeypatch, caplog, capfd, isolated_ai_artifacts
):
    password = "Synthetic-Recommendation-Marker!42"
    pipeline = Mock(return_value={
        "classe": 1,
        "niveau": "Moyen",
        "recommandations": [f"Votre mot de passe est {password}"],
    })
    monkeypatch.setattr(services, "_import_ai_pipeline", lambda: pipeline)

    with caplog.at_level("DEBUG"):
        with pytest.raises(RuntimeError) as error:
            evaluate_password(password)

    pipeline.assert_called_once()
    assert type(error.value) is RuntimeError
    assert password not in str(error.value)
    captured = capfd.readouterr()
    assert password not in caplog.text
    assert password not in captured.out
    assert password not in captured.err