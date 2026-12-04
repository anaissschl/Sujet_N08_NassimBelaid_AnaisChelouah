"""Contrat du lanceur local, sans ouvrir de socket ni utiliser la base réelle."""
import os
from unittest.mock import Mock

import pytest

import run_local


@pytest.mark.parametrize("scenario", [None, "medium"])
def test_local_launcher_is_loopback_only_and_simulation_is_explicit(monkeypatch, scenario):
    keys = ("SESSION_COOKIE_SECURE", "SECULOG_ENV", "EVALUATION_MOCK_ENABLED",
            "EVALUATION_MOCK_SCENARIO", "RATELIMIT_STORAGE_URI")
    # Sauvegarde/restauration par monkeypatch, même si main modifie os.environ.
    for key in keys:
        monkeypatch.setenv(key, "initial-test-value")
    app = Mock()

    def factory():
        assert os.environ["SESSION_COOKIE_SECURE"] == "0"
        assert os.environ["SECULOG_ENV"] == "development"
        assert os.environ["EVALUATION_MOCK_ENABLED"] == ("true" if scenario else "false")
        assert os.environ["EVALUATION_MOCK_SCENARIO"] == (scenario or "medium")
        assert os.environ["RATELIMIT_STORAGE_URI"] == "memory://"
        return app

    monkeypatch.setattr(run_local, "create_app", factory)
    argv = ["--port", "5001"]
    if scenario:
        argv += ["--scenario", scenario]
    run_local.main(argv)
    app.run.assert_called_once_with(host="127.0.0.1", port=5001, debug=False,
                                   use_reloader=False, use_debugger=False)
