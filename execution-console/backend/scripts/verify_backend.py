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

            providers = client.get("/providers")
            prov_json = providers.json() if providers.status_code == 200 else []
            prov_ids = {p.get("provider_id") for p in prov_json} if isinstance(prov_json, list) else set()
            ok &= _check(
                "GET /providers",
                providers.status_code == 200
                and {"mock_architect", "mock_critic", "mock_implementer"}.issubset(prov_ids)
                and all(p.get("requires_external_network") is False for p in prov_json),
                detail=f"status={providers.status_code}, body={providers.text}",
            )

            create_run = client.post(
                "/runs",
                json={
                    "raw_ask": "Create a persisted run and exercise mock provider fanout plus synthesis.",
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

            fanout = client.post(
                f"/runs/{run_id}/fanout",
                json={
                    "selected_providers": ["mock_architect", "mock_critic", "mock_implementer"],
                    "provider_roles": {
                        "mock_architect": "architect",
                        "mock_critic": "critic",
                        "mock_implementer": "implementer",
                    },
                },
            )
            fan_json = fanout.json() if fanout.status_code == 200 else {}
            ok &= _check(
                "POST /runs/{run_id}/fanout",
                fanout.status_code == 200
                and len(fan_json.get("provider_runs", [])) == 3
                and all(r.get("status") == "ok" for r in fan_json.get("provider_runs", [])),
                detail=f"status={fanout.status_code}, body={fanout.text}",
            )

            pr_list = client.get(f"/runs/{run_id}/provider-runs")
            ok &= _check(
                "GET /runs/{run_id}/provider-runs",
                pr_list.status_code == 200 and len(pr_list.json()) == 3,
                detail=f"status={pr_list.status_code}, body={pr_list.text}",
            )

            synthesize = client.post(f"/runs/{run_id}/synthesize", json={})
            syn = synthesize.json() if synthesize.status_code == 200 else {}
            ok &= _check(
                "POST /runs/{run_id}/synthesize",
                synthesize.status_code == 200
                and syn.get("best_answer")
                and syn.get("evidence_quality", "").startswith("mock_deterministic_local"),
                detail=f"status={synthesize.status_code}, body={synthesize.text}",
            )

            arts = client.get(f"/runs/{run_id}/artifacts")
            ok &= _check(
                "synthesis_summary artifact exists",
                arts.status_code == 200
                and any(a.get("artifact_type") == "synthesis_summary" for a in arts.json()),
                detail=f"status={arts.status_code}, body={arts.text}",
            )

            markdown_export = client.get(f"/runs/{run_id}/export/markdown")
            md_text = markdown_export.json().get("content_markdown", "") if markdown_export.status_code == 200 else ""
            ok &= _check(
                "GET /runs/{run_id}/export/markdown includes provider runs",
                markdown_export.status_code == 200
                and "content_markdown" in markdown_export.json()
                and "## Provider Runs" in md_text
                and "mock_architect" in md_text,
                detail=f"status={markdown_export.status_code}, body={markdown_export.text}",
            )

            json_export = client.get(f"/runs/{run_id}/export/json")
            j_body = json_export.json() if json_export.status_code == 200 else {}
            content = j_body.get("content") or {}
            ok &= _check(
                "GET /runs/{run_id}/export/json includes provider_runs",
                json_export.status_code == 200
                and "content" in j_body
                and "provider_runs" in content
                and len(content.get("provider_runs", [])) >= 3,
                detail=f"status={json_export.status_code}, body={json_export.text}",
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

        os.environ.pop("EXECUTION_CONSOLE_DB_PATH", None)

        if ok:
            print("PASS: backend verification complete")
            return 0

        print("FAIL: backend verification failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
