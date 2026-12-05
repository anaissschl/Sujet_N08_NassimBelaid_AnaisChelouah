import hashlib
import json
from pathlib import Path

import pytest

from app.modules.evaluation import routes
from app.modules.evaluation.contracts import (
    APPROVED_RECOMMENDATIONS, CLASS_TO_STRENGTH, recommendations_are_approved,
)


@pytest.mark.parametrize("strength", ["weak", "medium", "strong"])
def test_catalog_is_independent_of_strength(strength):
    assert recommendations_are_approved(strength, sorted(APPROVED_RECOMMENDATIONS))
    # Le contrat web existant tolère une liste vide ; le pipeline réel en produit au moins une.
    assert recommendations_are_approved(strength, [])


@pytest.mark.parametrize("strength, advice", [
    ("unknown", []), (None, []), ([], []), ("medium", None),
    ("medium", [False]), ("medium", ["Synthetic-unapproved-value"]),
    ("medium", ["<script>synthetic</script>"]),
    ("medium", ("Privilégiez un mot de passe plus long.",)),
])
def test_invalid_recommendations_are_rejected(strength, advice):
    assert not recommendations_are_approved(strength, advice)


def test_reference_cases_cover_contract(ai_reference_cases):
    assert {case["expected"]["classe"] for case in ai_reference_cases} == {0, 1, 2}
    assert len({case["id"] for case in ai_reference_cases}) == len(ai_reference_cases)
    assert any(len(case["password"]) == 72 for case in ai_reference_cases)
    assert any(case["password"].startswith(" ") for case in ai_reference_cases)
    labels = {0: "Faible", 1: "Moyen", 2: "Fort"}
    for case in ai_reference_cases:
        expected = case["expected"]
        assert expected["niveau"] == labels[expected["classe"]]
        assert expected["recommandations"]
        assert recommendations_are_approved(
            CLASS_TO_STRENGTH[expected["classe"]], expected["recommandations"]
        )


def test_reference_metadata_matches_artifact():
    root = Path(__file__).resolve().parents[2]
    reference = json.loads((Path(__file__).parent / "fixtures/ai_reference.json").read_text(encoding="utf-8"))
    model = root / "ai/models/password_strength_rf.joblib"
    config = json.loads((root / "ai/models/model_config.json").read_text(encoding="utf-8"))
    assert reference["model_sha256"] == hashlib.sha256(model.read_bytes()).hexdigest()
    for key in ("sklearn_version", "threshold_strong", "use_safety_control"):
        assert reference[key] == config[key]


def test_fake_is_injected_at_web_call_site(fake_ai_service):
    assert routes.evaluate_password is fake_ai_service
    result = routes.evaluate_password("Synthetic-test-only!")
    assert result["strength"] == "medium"
    assert recommendations_are_approved(result["strength"], result["recommendations"])
