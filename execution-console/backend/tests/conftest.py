import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test_execution_console.db"
    os.environ["EXECUTION_CONSOLE_DB_PATH"] = str(db_path)
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

    os.environ.pop("EXECUTION_CONSOLE_DB_PATH", None)
