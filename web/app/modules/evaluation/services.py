import os
import sys
from pathlib import Path
from types import MappingProxyType

from flask import current_app, has_app_context

def _import_ai_pipeline():
    """Importe le pipeline IA existant depuis la racine du projet."""

    project_root = Path(__file__).resolve().parents[4]
    root_path = str(project_root)

    if root_path not in sys.path:
        sys.path.insert(0, root_path)

    from ai.src.inference import evaluer_mot_de_passe

    return evaluer_mot_de_passe

class EvaluationUnavailableError(RuntimeError):
    """The evaluation service cannot run with the current configuration."""


_MOCK_RECOMMENDATIONS = MappingProxyType({
    "weak": (
        "Augmenter la longueur du mot de passe.",
        "Éviter les mots courants et les séquences prévisibles.",
        "Utiliser un mot de passe unique.",
    ),
    "medium": (
        "Augmenter la longueur du mot de passe.",
        "Éviter les motifs répétitifs.",
    ),
    "strong": (
        "Ne pas réutiliser ce mot de passe sur plusieurs services.",
        "Utiliser un gestionnaire de mots de passe.",
    ),
})


def _setting(name, default):
    return current_app.config.get(name, os.getenv(name, default))


def _mock_scenario():
    if not has_app_context():
        raise EvaluationUnavailableError("Le contexte d'évaluation est indisponible.")

    environment = _setting("SECULOG_ENV", "production")
    if environment == "production":
        raise EvaluationUnavailableError("Le service d'évaluation est indisponible en production.")
    if environment not in ("development", "test"):
        raise EvaluationUnavailableError("L'environnement SécuLog est invalide.")
    if environment == "test" and not current_app.testing:
        raise EvaluationUnavailableError("Le profil test exige une application Flask de test.")

    enabled = _setting("EVALUATION_MOCK_ENABLED", False)
    if isinstance(enabled, str):
        enabled = enabled.strip().lower()
    if enabled is False or enabled in ("0", "false"):
        raise EvaluationUnavailableError("Le mode d'évaluation simulé est désactivé.")
    if enabled is not True and enabled not in ("1", "true"):
        raise EvaluationUnavailableError("L'activation du mode simulé est invalide.")

    scenario = _setting("EVALUATION_MOCK_SCENARIO", "medium")
    if not isinstance(scenario, str) or scenario not in _MOCK_RECOMMENDATIONS:
        raise EvaluationUnavailableError("Le scénario d'évaluation simulé est inconnu.")
    return scenario


def is_evaluation_simulated() -> bool:
    """Report whether the current configuration allows a simulated result."""
    try:
        _mock_scenario()
    except EvaluationUnavailableError:
        return False
    return True


def evaluate_password(password: str) -> dict:
    """Return the configured fictitious result. The input is reserved for real inference."""
    del password
    scenario = _mock_scenario()
    return {
        "strength": scenario,
        "recommendations": list(_MOCK_RECOMMENDATIONS[scenario]),
    }


def recommendations_are_approved(strength: str, recommendations: object) -> bool:
    """Validate displayable recommendations against the active backend's catalog."""
    approved = _MOCK_RECOMMENDATIONS.get(strength)
    return approved is not None and isinstance(recommendations, list) and all(
        isinstance(item, str) and item in approved for item in recommendations
    )
