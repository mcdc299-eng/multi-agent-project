from __future__ import annotations

import sys
from pathlib import Path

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
    client = TestClient(app)
    ok = True

    health = client.get("/health")
    ok &= _check(
        "GET /health",
        health.status_code == 200
        and health.json().get("status") == "ok"
        and health.json().get("service") == "execution-console",
        detail=f"status={health.status_code}, body={health.text}",
    )

    reframe = client.post(
        "/prompts/reframe",
        json={
            "raw_ask": "Implement a minimal endpoint and validate with clear checks.",
            "run_type": "implementation",
            "sensitivity": "project-related",
        },
    )
    ok &= _check(
        "POST /prompts/reframe",
        reframe.status_code == 200 and "reframed_prompt" in reframe.json(),
        detail=f"status={reframe.status_code}, body={reframe.text}",
    )

    implementation = client.post(
        "/implementation-task",
        json={
            "reframed_prompt": reframe.json().get("reframed_prompt", ""),
            "target": "cursor",
        },
    )
    ok &= _check(
        "POST /implementation-task",
        implementation.status_code == 200
        and implementation.json().get("target") == "cursor",
        detail=f"status={implementation.status_code}, body={implementation.text}",
    )

    compress = client.post(
        "/runs/compress",
        json={
            "run_type": "implementation",
            "input_text": "Implement endpoint updates and validate through deterministic tests.",
        },
    )
    ok &= _check(
        "POST /runs/compress",
        compress.status_code == 200
        and compress.json().get("compressed_output_type") == "implementation_task",
        detail=f"status={compress.status_code}, body={compress.text}",
    )

    if ok:
        print("PASS: backend verification complete")
        return 0

    print("FAIL: backend verification failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
