from __future__ import annotations

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app


def _check(name: str, condition: bool, detail: str = "") -> bool:
    if condition:
        print(f"PASS: {name}")
        return True
    suffix = f" ({detail})" if detail else ""
    print(f"FAIL: {name}{suffix}")
    return False


def main() -> int:
    with TemporaryDirectory() as temp_dir:
        os.environ["EXECUTION_CONSOLE_DB_PATH"] = str(Path(temp_dir) / "verify_execution_console.db")
        with TestClient(app) as client:
            ok = True

            health = client.get("/health")
            ok &= _check(
                "GET /health",
                health.status_code == 200
                and health.json().get("status") == "ok"
                and health.json().get("service") == "execution-console",
                detail=f"status={health.status_code}, body={health.text}",
            )

            create_run = client.post(
                "/runs",
                json={
                    "raw_ask": "Create a persisted run and generate execution artifacts.",
                    "run_type": "implementation",
                    "sensitivity": "project-related",
                },
            )
            run_id = create_run.json().get("id") if create_run.status_code == 200 else ""
            ok &= _check(
                "POST /runs",
                create_run.status_code == 200 and bool(run_id),
                detail=f"status={create_run.status_code}, body={create_run.text}",
            )

            reframe = client.post(f"/runs/{run_id}/reframe")
            ok &= _check(
                "POST /runs/{run_id}/reframe",
                reframe.status_code == 200 and "reframed_prompt" in reframe.json(),
                detail=f"status={reframe.status_code}, body={reframe.text}",
            )

            compress = client.post(f"/runs/{run_id}/compress")
            ok &= _check(
                "POST /runs/{run_id}/compress",
                compress.status_code == 200
                and compress.json().get("compressed_output_type") == "implementation_task",
                detail=f"status={compress.status_code}, body={compress.text}",
            )

            implementation = client.post(
                f"/runs/{run_id}/implementation-task",
                json={"target": "cursor"},
            )
            ok &= _check(
                "POST /runs/{run_id}/implementation-task",
                implementation.status_code == 200
                and implementation.json().get("target") == "cursor",
                detail=f"status={implementation.status_code}, body={implementation.text}",
            )

            artifacts = client.get(f"/runs/{run_id}/artifacts")
            ok &= _check(
                "GET /runs/{run_id}/artifacts",
                artifacts.status_code == 200 and len(artifacts.json()) >= 1,
                detail=f"status={artifacts.status_code}, body={artifacts.text}",
            )

            markdown_export = client.get(f"/runs/{run_id}/export/markdown")
            ok &= _check(
                "GET /runs/{run_id}/export/markdown",
                markdown_export.status_code == 200
                and "content_markdown" in markdown_export.json(),
                detail=f"status={markdown_export.status_code}, body={markdown_export.text}",
            )

            json_export = client.get(f"/runs/{run_id}/export/json")
            ok &= _check(
                "GET /runs/{run_id}/export/json",
                json_export.status_code == 200 and "content" in json_export.json(),
                detail=f"status={json_export.status_code}, body={json_export.text}",
            )

        os.environ.pop("EXECUTION_CONSOLE_DB_PATH", None)

        if ok:
            print("PASS: backend verification complete")
            return 0

        print("FAIL: backend verification failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
