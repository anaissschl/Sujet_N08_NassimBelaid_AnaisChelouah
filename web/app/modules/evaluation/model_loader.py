"""Chargement et validation des artefacts IA de confiance."""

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

def _validate_config(config):
    """Vérifie la conformité de la configuration IA."""

    import sklearn

    if not isinstance(config, dict):
        raise ValueError("Configuration IA invalide.")

    if config.get("model_name") != "Random Forest":
        raise ValueError("Nom du modèle IA invalide.")

    if config.get("model_version") != "1.0":
        raise ValueError("Version du modèle IA invalide.")

    if config.get("sklearn_version") != sklearn.__version__:
        raise ValueError("Version scikit-learn incompatible.")

    features = config.get("features")

    if (
        not isinstance(features, list)
        or len(features) != 9
        or not all(
            isinstance(feature, str)
            for feature in features
        )
        or len(set(features)) != 9
    ):
        raise ValueError("Caractéristiques IA invalides.")

    if config.get("classes") != {
        "0": "Faible",
        "1": "Moyen",
        "2": "Fort",
    }:
        raise ValueError("Classes IA invalides.")

    threshold = config.get("threshold_strong")

    if (
        type(threshold) not in (int, float)
        or threshold != 0.5
    ):
        raise ValueError("Seuil de prédiction invalide.")

    if config.get("use_safety_control") is not True:
        raise ValueError(
        "Le contrôle de prudence doit être activé."
        )

    max_length = config.get("max_input_length")

    if type(max_length) is not int or max_length != 72:
        raise ValueError("Longueur maximale invalide.")


def _validate_model(model, config):
    """Vérifie la compatibilité du modèle avec le pipeline IA."""

    from sklearn.ensemble import RandomForestClassifier
    from sklearn.utils.validation import check_is_fitted

    from .contracts import CLASS_TO_STRENGTH
    from .services import _import_ai_pipeline

    if not isinstance(model, RandomForestClassifier):
        raise ValueError("Type du modèle IA incompatible.")

    check_is_fitted(
        model,
        attributes=[
            "estimators_",
            "n_features_in_",
            "feature_names_in_",
            "classes_",
            "n_outputs_",
        ],
    )

    if model.n_outputs_ != 1:
        raise ValueError("Nombre de sorties IA invalide.")

    if model.n_features_in_ != len(config["features"]):
        raise ValueError("Nombre de caractéristiques incompatible.")

    if list(model.feature_names_in_) != config["features"]:
        raise ValueError("Ordre des caractéristiques incompatible.")

    model_classes = model.classes_.tolist()

    if (
        not isinstance(model_classes, list)
        or not all(type(value) is int for value in model_classes)
        or model_classes != [0, 1, 2]
    ):
        raise ValueError("Classes du modèle incompatibles.")

    # Réutiliser le mécanisme d'importation validé en 4.1.2.
    _import_ai_pipeline()

    from ai.src.features import extract_features
    from ai.src.inference import CLASSES

    # Chaîne synthétique fixe, jamais une entrée utilisateur.
    extracted_features = extract_features("Synthetic!42")

    if list(extracted_features.keys()) != config["features"]:
        raise ValueError("Extracteur de caractéristiques incompatible.")

    configured_classes = {
        int(key): value
        for key, value in config["classes"].items()
    }

    if CLASSES != configured_classes:
        raise ValueError("Classes du pipeline incompatibles.")

    if set(CLASS_TO_STRENGTH) != set(model_classes):
        raise ValueError("Classes du contrat web incompatibles.")

def _load_model_and_config():
    """Lit, charge et valide les artefacts sans modifier le cache."""

    config = json.loads(
        _CONFIG_PATH.read_text(encoding="utf-8")
    )

    _validate_config(config)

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

    _validate_model(model, config)

    return model, config


def get_model_and_config():
    """Retourne les artefacts après leur premier chargement réussi."""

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