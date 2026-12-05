"""Chargement paresseux des artefacts IA de confiance."""

import hashlib
import io
import json
import warnings
from pathlib import Path
from threading import Lock


_PROJECT_ROOT = Path(__file__).resolve().parents[4]

_MODELS_DIR = _PROJECT_ROOT / "ai" / "models"

_MODEL_PATH = _MODELS_DIR / "password_strength_rf.joblib"
_CONFIG_PATH = _MODELS_DIR / "model_config.json"

_MODEL_SHA256 = (
    "c8703efd0985bbf49e88f79e20eadbb5b45809614a371ca95e5819fba222fb1f"
)

_load_lock = Lock()
_loaded = None


def _load_model_and_config():
    """Lit et charge les artefacts, sans modifier le cache."""

    config = json.loads(
        _CONFIG_PATH.read_text(encoding="utf-8")
    )

    if not isinstance(config, dict):
        raise ValueError("Configuration IA invalide.")

    model_bytes = _MODEL_PATH.read_bytes()

    if hashlib.sha256(model_bytes).hexdigest() != _MODEL_SHA256:
        raise ValueError("Empreinte du modèle IA invalide.")

    import joblib
    from sklearn.exceptions import InconsistentVersionWarning

    with warnings.catch_warnings():
        warnings.simplefilter(
            "error",
            InconsistentVersionWarning
        )

        model = joblib.load(io.BytesIO(model_bytes))

    return model, config


def get_model_and_config():
    """Retourne les mêmes artefacts après le premier chargement réussi."""

    global _loaded

    with _load_lock:
        if _loaded is None:
            try:
                _loaded = _load_model_and_config()

            except Exception:
                from .services import EvaluationUnavailableError

                raise EvaluationUnavailableError(
                    "Le modèle IA ou sa configuration est indisponible."
                ) from None

        return _loaded