"""Doublures et références synthétiques, exclusivement utilisées par pytest."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.modules.evaluation import routes


@pytest.fixture
def ai_reference_cases():
    path = Path(__file__).resolve().parent / "fixtures" / "ai_reference.json"
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


@pytest.fixture
def fake_ai_service(monkeypatch):
    """Patch du point d'appel de la route, pas du validateur de résultats."""
    service = Mock(return_value={
        "strength": "medium",
        "recommendations": ["Privilégiez un mot de passe plus long."],
    })
    monkeypatch.setattr(routes, "evaluate_password", service)
    return service
