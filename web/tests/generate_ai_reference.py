"""Génère des références à partir du pipeline original et d'entrées synthétiques.
À exécuter uniquement en développement, avec un artefact Joblib de confiance.
"""
import hashlib
import json
import sys
import warnings
from pathlib import Path

import joblib
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import InconsistentVersionWarning

ROOT = Path(__file__).resolve().parents[2]
AI = ROOT / "ai"
sys.path.insert(0, str(AI / "src"))
from inference import evaluer_mot_de_passe

# Valeurs publiques inventées pour les tests, jamais des mots de passe utilisateurs.
SYNTHETIC_CASES = {
    "digits": "123456",
    "common_example": "password",
    "short": "a",
    "mixed_short": "Test2026!",
    "mixed_medium": "Bonjour2026",
    "mixed_long": "xK9!mQ2#vL7@pR4",
    "repetitions": "aaaabbbb1111",
    "sequence": "abc123XYZ",
    "unicode_spaces": "  éÀ Test42!  ",
    "only_spaces": "   ",
    "max_length": "X7! " * 18,
    "long_mixed": "Q8!vK3@tM9#zR2$pL6%fN4",
    "long_letters": "syntheseexemple",
    "mixed_digits": "M4t2R8z6",
    "emoji": "Éx7!🔒ABC",
}


def main():
    warnings.simplefilter("error", InconsistentVersionWarning)
    config = json.loads((AI / "models/model_config.json").read_text(encoding="utf-8"))
    model_path = AI / "models/password_strength_rf.joblib"
    if sklearn.__version__ != config["sklearn_version"]:
        raise RuntimeError("Version scikit-learn incompatible.")
    model = joblib.load(model_path)
    if not isinstance(model, RandomForestClassifier):
        raise RuntimeError("Type de modèle inattendu.")
    if list(model.classes_) != [0, 1, 2] or model.n_features_in_ != len(config["features"]):
        raise RuntimeError("Contrat du modèle invalide.")
    cases = []
    for case_id, password in SYNTHETIC_CASES.items():
        result = evaluer_mot_de_passe(
            password, model, config["features"],
            seuil=config["threshold_strong"],
            avec_controle=config["use_safety_control"],
        )
        cases.append({"id": case_id, "password": password, "expected": result})
        print(case_id, result["classe"], result["niveau"])
    classes = {case["expected"]["classe"] for case in cases}
    if classes != {0, 1, 2}:
        raise RuntimeError(f"Couverture des classes incomplète : {sorted(classes)}")
    data = {
        "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "sklearn_version": sklearn.__version__,
        "threshold_strong": config["threshold_strong"],
        "use_safety_control": config["use_safety_control"],
        "cases": cases,
    }
    target = Path(__file__).resolve().parent / "fixtures" / "ai_reference.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Références générées : {len(cases)} cas, trois classes couvertes.")


if __name__ == "__main__":
    main()
