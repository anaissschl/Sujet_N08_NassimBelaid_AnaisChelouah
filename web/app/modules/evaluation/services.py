"""Service web sécurisé d'évaluation utilisant le modèle IA entraîné."""

import sys
from pathlib import Path

from .contracts import (
    CLASS_TO_STRENGTH,
    recommendations_are_approved,
)
from .forms import MAX_PASSWORD_LENGTH
from .model_loader import get_model_and_config


class EvaluationUnavailableError(RuntimeError):
    """The evaluation service cannot run with the current configuration."""


def _import_ai_pipeline():
    """Importe le pipeline IA existant depuis la racine du projet."""
    project_root = Path(__file__).resolve().parents[4]
    root_path = str(project_root)

    if root_path not in sys.path:
        sys.path.insert(0, root_path)

    from ai.src.inference import evaluer_mot_de_passe

    return evaluer_mot_de_passe


def is_evaluation_simulated() -> bool:
    """Compatibilité temporaire avec les anciennes routes Flask."""
    return False


def _validate_password(password: str) -> None:
    """Valide l'entrée sans la modifier."""
    if not isinstance(password, str) or not password:
        raise ValueError("Mot de passe non valide.")

    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError("Longueur supérieure au périmètre évalué.")


def _adapt_ai_result(result, config) -> dict:
    """Valide et adapte strictement la sortie du pipeline original."""
    if type(result) is not dict:
        raise ValueError("Résultat IA invalide.")

    if set(result) != {"classe", "niveau", "recommandations"}:
        raise ValueError("Structure du résultat IA invalide.")

    classe = result["classe"]
    if type(classe) is not int or classe not in CLASS_TO_STRENGTH:
        raise ValueError("Classe IA invalide.")

    niveau = result["niveau"]
    if type(niveau) is not str or niveau != config["classes"][str(classe)]:
        raise ValueError("Niveau IA incohérent.")

    strength = CLASS_TO_STRENGTH[classe]
    recommendations = result["recommandations"]

    if not recommendations_are_approved(strength, recommendations):
        raise ValueError("Recommandations IA invalides.")

    if not recommendations:
        raise ValueError("Recommandations IA absentes.")

    return {
        "strength": strength,
        "recommendations": list(recommendations),
    }


def evaluate_password(password: str) -> dict:
    """Évalue un mot de passe sans persistance ni journalisation."""
    _validate_password(password)

    unavailable = False

    try:
        model, config = get_model_and_config()
    except EvaluationUnavailableError:
        unavailable = True
    except Exception:
        unavailable = False
    else:
        try:
            pipeline = _import_ai_pipeline()
            result = pipeline(
                password,
                modele=model,
                colonnes=config["features"],
                seuil=config["threshold_strong"],
                avec_controle=config["use_safety_control"],
            )
            return _adapt_ai_result(result, config)
        except Exception:
            unavailable = False

    # Ne pas propager l'exception technique d'origine.
    if unavailable:
        raise EvaluationUnavailableError(
            "Le service d'évaluation est actuellement indisponible."
        ) from None

    raise RuntimeError(
        "Une erreur interne est survenue pendant l'évaluation."
    ) from None