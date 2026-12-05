"""Contrat du lanceur local, sans ouvrir de socket ni utiliser la base réelle."""
import os
from unittest.mock import Mock

import pytest

import run_local


@pytest.mark.parametrize("argv, expected_port", [
    pytest.param([], 5001, id="default-port"),
    pytest.param(["--port", "5002"], 5002, id="custom-port"),
])
def test_local_launcher_is_loopback_only(
    monkeypatch, argv, expected_port
):
    keys = (
        "SESSION_COOKIE_SECURE",
        "SECULOG_ENV",
        "RATELIMIT_STORAGE_URI",
    )

    for key in keys:
        monkeypatch.setenv(key, "initial-test-value")

    monkeypatch.delenv("EVALUATION_MOCK_ENABLED", raising=False)
    monkeypatch.delenv("EVALUATION_MOCK_SCENARIO", raising=False)

    app = Mock()

    def factory():
        assert os.environ["SESSION_COOKIE_SECURE"] == "0"
        assert os.environ["SECULOG_ENV"] == "development"
        assert os.environ["RATELIMIT_STORAGE_URI"] == "memory://"

        assert "EVALUATION_MOCK_ENABLED" not in os.environ
        assert "EVALUATION_MOCK_SCENARIO" not in os.environ

        return app

    monkeypatch.setattr(run_local, "create_app", factory)

    run_local.main(argv)

    app.run.assert_called_once_with(
        host="127.0.0.1",
        port=expected_port,
        debug=False,
        use_reloader=False,
        use_debugger=False,
    )


@pytest.mark.parametrize("port", ["0", "-1", "65536", "invalid"])
def test_local_launcher_rejects_invalid_ports(monkeypatch, port):
    factory = Mock()
    monkeypatch.setattr(run_local, "create_app", factory)

    with pytest.raises(SystemExit) as error:
        run_local.main(["--port", port])

    assert error.value.code == 2
    factory.assert_not_called()


def test_local_launcher_rejects_legacy_simulation_argument(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(run_local, "create_app", factory)

    with pytest.raises(SystemExit) as error:
        run_local.main(["--scenario", "medium"])

    assert error.value.code == 2
    factory.assert_not_called()