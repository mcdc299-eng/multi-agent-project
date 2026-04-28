import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _isolate_real_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent accidental outbound calls if a developer machine has .env keys; tests opt-in explicitly."""
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS", "false")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("EXECUTION_CONSOLE_AUTH_ENABLED", "false")
    monkeypatch.delenv("EXECUTION_CONSOLE_AUTH_USERNAME", raising=False)
    monkeypatch.delenv("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", raising=False)
    monkeypatch.delenv("EXECUTION_CONSOLE_SESSION_SECRET", raising=False)


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test_execution_console.db"
    os.environ["EXECUTION_CONSOLE_DB_PATH"] = str(db_path)
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

    os.environ.pop("EXECUTION_CONSOLE_DB_PATH", None)
