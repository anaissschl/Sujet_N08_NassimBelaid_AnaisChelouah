"""Tests permanents de la phase 4.1.7 (entrées synthétiques uniquement)."""

import builtins
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import traceback
import warnings
from concurrent.futures import ThreadPoolExecutor
from copy import copy, deepcopy
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

import joblib
import numpy as np
import pytest
from flask import session
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import InconsistentVersionWarning
from sqlalchemy import event

from app.extensions import db
from app.modules.evaluation import model_loader, services
from app.modules.evaluation.contracts import CLASS_TO_STRENGTH
from app.modules.evaluation.services import EvaluationUnavailableError


ROOT = Path(__file__).resolve().parents[2]
REFERENCE = Path(__file__).resolve().parent / "fixtures" / "ai_reference.json"
CONFIG = ROOT / "ai" / "models" / "model_config.json"
MODEL = ROOT / "ai" / "models" / "password_strength_rf.joblib"


@pytest.fixture
def fresh_loader(monkeypatch):
    """Isole le cache pour les tests qui déclenchent un chargement."""
    monkeypatch.setattr(model_loader, "_loaded", None)
    return model_loader


@pytest.fixture
def original_config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def test_trusted_artifact_matches_versioned_reference():
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    assert hashlib.sha256(MODEL.read_bytes()).hexdigest() == reference["model_sha256"]
    assert model_loader._MODEL_SHA256 == reference["model_sha256"]


def test_import_does_not_load_model_in_fresh_process():
    # Un nouveau processus empêche un cache préexistant de masquer un défaut.
    code = """
from unittest.mock import patch
import joblib
with patch.object(joblib, 'load') as load:
    from app.modules.evaluation import services, model_loader
    assert model_loader._loaded is None
    load.assert_not_called()
"""
    subprocess.run([sys.executable, "-c", code], cwd=ROOT / "web",
                   check=True, timeout=60)


def test_concurrent_first_calls_load_model_and_config_once(fresh_loader, monkeypatch):
    load = Mock(wraps=joblib.load)
    read_text = Path.read_text
    config_reads = []

    def tracked_read(path, *args, **kwargs):
        if path == fresh_loader._CONFIG_PATH:
            config_reads.append(path)
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(joblib, "load", load)
    monkeypatch.setattr(Path, "read_text", tracked_read)
    barrier = Barrier(8)

    def worker(_):
        barrier.wait(timeout=20)
        return fresh_loader.get_model_and_config()

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(worker, range(8)))

    assert load.call_count == 1
    assert len(config_reads) == 1
    assert all(result is results[0] for result in results)
    assert fresh_loader.get_model_and_config() is results[0]
    assert load.call_count == 1
    assert len(config_reads) == 1


def test_real_model_metadata_matches_configuration(original_config):
    model, config = model_loader.get_model_and_config()
    assert config == original_config
    assert isinstance(model, RandomForestClassifier)
    assert model.n_features_in_ == 9
    assert list(model.feature_names_in_) == config["features"]
    assert model.classes_.tolist() == [0, 1, 2]
    assert model.n_outputs_ == 1
    assert config["threshold_strong"] == 0.5
    assert config["use_safety_control"] is True
    assert config["max_input_length"] == 72
    services._import_ai_pipeline()
    from ai.src.features import extract_features
    assert list(extract_features("Synthetic!42")) == config["features"]


@pytest.mark.parametrize("index", range(15))
def test_reference_case_exact_parity(ai_reference_cases, index):
    # Chaque référence est un cas pytest séparé, sans régénération du JSON.
    assert len(ai_reference_cases) == 15
    case = ai_reference_cases[index]
    model, config = model_loader.get_model_and_config()
    pipeline = services._import_ai_pipeline()
    original = pipeline(
        case["password"], modele=model, colonnes=config["features"],
        seuil=config["threshold_strong"],
        avec_controle=config["use_safety_control"],
    )
    assert original == case["expected"], case["id"]
    assert services.evaluate_password(case["password"]) == {
        "strength": CLASS_TO_STRENGTH[original["classe"]],
        "recommendations": original["recommandations"],
    }, case["id"]


@pytest.mark.parametrize("key, value", [
    pytest.param("model_name", "Decision Tree", id="model-name"),
    pytest.param("model_version", "2.0", id="model-version"),
    pytest.param("sklearn_version", "0.0.0", id="sklearn-version"),
    pytest.param("features", ["length"], id="feature-count"),
    pytest.param("features", ["length"] * 9, id="duplicate-features"),
    pytest.param("classes", {"0": "Faible"}, id="classes"),
    pytest.param("threshold_strong", 0.9, id="threshold"),
    pytest.param("threshold_strong", "0.5", id="threshold-type"),
    pytest.param("use_safety_control", False, id="safety-disabled"),
    pytest.param("use_safety_control", "true", id="safety-type"),
    pytest.param("max_input_length", 73, id="length"),
    pytest.param("max_input_length", "72", id="length-type"),
])
def test_invalid_config_rejected_before_deserialization(
    fresh_loader, original_config, monkeypatch, tmp_path, key, value
):
    original_config[key] = value
    path = tmp_path / "config.json"
    path.write_text(json.dumps(original_config), encoding="utf-8")
    monkeypatch.setattr(fresh_loader, "_CONFIG_PATH", path)
    load = Mock()
    monkeypatch.setattr(joblib, "load", load)
    with pytest.raises(EvaluationUnavailableError):
        fresh_loader.get_model_and_config()
    load.assert_not_called()
    assert fresh_loader._loaded is None


@pytest.mark.parametrize("fault", [
    "missing-config", "malformed-config", "non-object-config",
    "missing-model", "altered-model",
])
def test_bad_artifacts_never_deserialized(fresh_loader, monkeypatch, tmp_path, fault):
    if fault.endswith("config"):
        path = tmp_path / "config.json"
        if fault == "malformed-config":
            path.write_text("{", encoding="utf-8")
        elif fault == "non-object-config":
            path.write_text("[]", encoding="utf-8")
        monkeypatch.setattr(fresh_loader, "_CONFIG_PATH", path)
    else:
        path = tmp_path / "model.joblib"
        if fault == "altered-model":
            # Ne jamais désérialiser ces octets non approuvés.
            path.write_bytes(b"synthetic-invalid-artifact")
        monkeypatch.setattr(fresh_loader, "_MODEL_PATH", path)
    load = Mock()
    monkeypatch.setattr(joblib, "load", load)
    with pytest.raises(EvaluationUnavailableError):
        fresh_loader.get_model_and_config()
    load.assert_not_called()
    assert fresh_loader._loaded is None


@pytest.mark.parametrize("fault", ["read-error", "version-warning", "wrong-type"])
def test_deserialization_or_model_failure_does_not_fill_cache(
    fresh_loader, monkeypatch, fault
):
    def broken_load(*args, **kwargs):
        if fault == "read-error":
            raise OSError("Synthetic deserialization failure")
        if fault == "version-warning":
            warnings.warn(InconsistentVersionWarning(
                estimator_name="RandomForestClassifier",
                current_sklearn_version="1.9.1",
                original_sklearn_version="0.0.0",
            ))
        return object()

    load = Mock(side_effect=broken_load)
    monkeypatch.setattr(joblib, "load", load)
    with pytest.raises(EvaluationUnavailableError):
        fresh_loader.get_model_and_config()
    load.assert_called_once()
    assert fresh_loader._loaded is None


@pytest.mark.parametrize("fault", [
    "unfitted", "feature-count", "feature-order", "classes",
    "missing-class", "outputs", "config-order",
])
def test_incompatible_model_metadata_rejected(fault):
    model, config = model_loader.get_model_and_config()
    candidate = copy(model)
    config = deepcopy(config)
    if fault == "unfitted":
        candidate = RandomForestClassifier()
    elif fault == "feature-count":
        candidate.n_features_in_ = 8
    elif fault == "feature-order":
        candidate.feature_names_in_ = model.feature_names_in_[::-1].copy()
    elif fault == "classes":
        candidate.classes_ = np.array([0, 1, 3])
    elif fault == "missing-class":
        candidate.classes_ = np.array([0, 1])
    elif fault == "outputs":
        candidate.n_outputs_ = 2
    elif fault == "config-order":
        config["features"].reverse()
    with pytest.raises(ValueError):
        model_loader._validate_model(candidate, config)


def test_retry_after_failure_loads_real_model_and_reuses_cache(fresh_loader, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(fresh_loader, "_MODEL_SHA256", "0" * 64)
        with pytest.raises(EvaluationUnavailableError):
            fresh_loader.get_model_and_config()
        assert fresh_loader._loaded is None
    load = Mock(wraps=joblib.load)
    monkeypatch.setattr(joblib, "load", load)
    first = fresh_loader.get_model_and_config()
    assert fresh_loader.get_model_and_config() is first
    load.assert_called_once()


@pytest.mark.parametrize("outcome", ["success", "unavailable", "internal-error"])
def test_service_has_no_persistence_or_sensitive_output(
    app, monkeypatch, tmp_path, caplog, capfd, outcome
):
    # Le modèle est préchargé pour isoler la confidentialité des évaluations.
    cached = model_loader.get_model_and_config()
    config_before = deepcopy(cached[1])
    password = f"Synthetic-Privacy-{uuid4()}!"
    markers = [password, hashlib.sha256(password.encode()).hexdigest(),
               hashlib.sha512(password.encode()).hexdigest()]

    if outcome == "unavailable":
        monkeypatch.setattr(services, "get_model_and_config", Mock(
            side_effect=EvaluationUnavailableError(password)))
    elif outcome == "internal-error":
        monkeypatch.setattr(services, "_import_ai_pipeline", lambda: Mock(
            side_effect=RuntimeError(password)))

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with app.test_request_context():
        session["synthetic_test_state"] = "unchanged"
        state_before = dict(session)
        engine = db.engine

        def snapshot():
            with engine.connect() as connection:
                return tuple(connection.connection.driver_connection.iterdump())

        database_before = snapshot()

        def deny_sql(*args, **kwargs):
            pytest.fail("The inference service must not execute SQL")

        # Détecte les écritures Python usuelles, y compris hors de tmp_path.
        def guard_open(original):
            def guarded(file, mode="r", *args, **kwargs):
                if any(flag in mode for flag in "wax+"):
                    pytest.fail("The inference service attempted a file write")
                return original(file, mode, *args, **kwargs)
            return guarded

        original_os_open = os.open
        def guard_os_open(path, flags, *args, **kwargs):
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                pytest.fail("The inference service attempted a file write")
            return original_os_open(path, flags, *args, **kwargs)

        event.listen(engine, "before_cursor_execute", deny_sql)
        try:
            with monkeypatch.context() as patch, caplog.at_level("DEBUG"):
                patch.setattr(builtins, "open", guard_open(builtins.open))
                patch.setattr(io, "open", guard_open(io.open))
                patch.setattr(os, "open", guard_os_open)
                if outcome == "success":
                    result = services.evaluate_password(password)
                    assert set(result) == {"strength", "recommendations"}
                    surface = repr(result)
                else:
                    expected = (EvaluationUnavailableError if outcome == "unavailable"
                                else RuntimeError)
                    with pytest.raises(expected) as error:
                        services.evaluate_password(password)
                    assert type(error.value) is expected
                    surface = "".join(traceback.format_exception(
                        type(error.value), error.value, error.value.__traceback__))
        finally:
            event.remove(engine, "before_cursor_execute", deny_sql)

        assert dict(session) == state_before
        assert snapshot() == database_before

    captured = capfd.readouterr()
    for marker in markers:
        assert all(marker not in text for text in (
            surface, caplog.text, captured.out, captured.err,
            repr(state_before), repr(database_before),
        ))
    assert not list(tmp_path.iterdir())
    assert model_loader._loaded is cached
    assert cached[1] == config_before
 
def test_safety_control_downgrades_predictable_password():
    """Vérifie l'application effective du contrôle de prudence."""

    model, config = model_loader.get_model_and_config()
    pipeline = services._import_ai_pipeline()

    password = "X7! " * 18

    assert config["use_safety_control"] is True

    without_safety = pipeline(
        password,
        modele=model,
        colonnes=config["features"],
        seuil=config["threshold_strong"],
        avec_controle=False,
    )

    with_safety = pipeline(
        password,
        modele=model,
        colonnes=config["features"],
        seuil=config["threshold_strong"],
        avec_controle=True,
    )

    assert without_safety["classe"] == 2
    assert with_safety["classe"] == 0

    assert (
        without_safety["recommandations"]
        == with_safety["recommandations"]
    )

    result = services.evaluate_password(password)

    assert result == {
        "strength": "weak",
        "recommendations": with_safety["recommandations"],
    }