from __future__ import annotations

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.main import app


def _check(name: str, condition: bool, detail: str = "") -> bool:
    if condition:
        print(f"PASS: {name}")
        return True
    suffix = f" ({detail})" if detail else ""
    print(f"FAIL: {name}{suffix}")
    return False


def _truthy_env(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in ("1", "true", "yes", "on")


def _optional_real_provider_smoke() -> None:
    """Best-effort live call when caller had keys + ENABLE_REAL_PROVIDERS; never required for exit 0."""
    if not _truthy_env(os.environ.get("ENABLE_REAL_PROVIDERS")):
        print("SKIP: optional real provider smoke (ENABLE_REAL_PROVIDERS not true in restored env)")
        return
    okey = (os.environ.get("OPENAI_API_KEY") or "").strip()
    akey = (os.environ.get("ANTHROPIC_API_KEY") or "").strip()
    if not okey or not akey:
        print("SKIP: optional real provider smoke (missing OPENAI_API_KEY or ANTHROPIC_API_KEY)")
        return

    print("INFO: optional real provider smoke (live network) starting...")
    try:
        with TemporaryDirectory() as temp_dir:
            os.environ["EXECUTION_CONSOLE_DB_PATH"] = str(Path(temp_dir) / "verify_real_smoke.db")
            with TestClient(app) as client:
                cr = client.post(
                    "/runs",
                    json={
                        "raw_ask": "Reply with exactly: smoke-ok",
                        "run_type": "implementation",
                        "sensitivity": "shareable",
                    },
                )
                if cr.status_code != 200:
                    print(f"WARN: optional smoke create run failed: {cr.text}")
                    return
                run_id = cr.json()["id"]
                rf = client.post(f"/runs/{run_id}/reframe")
                if rf.status_code != 200:
                    print(f"WARN: optional smoke reframe failed: {rf.text}")
                    return
                fan = client.post(
                    f"/runs/{run_id}/fanout",
                    json={
                        "selected_providers": ["openai_responses", "anthropic_messages"],
                        "provider_roles": {
                            "openai_responses": "implementer",
                            "anthropic_messages": "critic",
                        },
                    },
                )
                if fan.status_code != 200:
                    print(f"WARN: optional smoke fanout failed: {fan.text}")
                    return
                rows = fan.json().get("provider_runs", [])
                if len(rows) != 2:
                    print(f"WARN: optional smoke expected 2 provider runs, got {len(rows)}")
                    return
                if any(r.get("status") != "success" for r in rows):
                    print(f"WARN: optional smoke had non-success rows: {rows}")
                    return
        print("PASS: optional real provider smoke (live network)")
    except Exception as exc:  # noqa: BLE001
        print(f"WARN: optional real provider smoke error: {exc}")
    finally:
        os.environ.pop("EXECUTION_CONSOLE_DB_PATH", None)


def main() -> int:
    env_snapshot = {
        "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY"),
        "ANTHROPIC_API_KEY": os.environ.get("ANTHROPIC_API_KEY"),
        "ENABLE_REAL_PROVIDERS": os.environ.get("ENABLE_REAL_PROVIDERS"),
        "EXECUTION_CONSOLE_AUTH_ENABLED": os.environ.get("EXECUTION_CONSOLE_AUTH_ENABLED"),
        "EXECUTION_CONSOLE_AUTH_USERNAME": os.environ.get("EXECUTION_CONSOLE_AUTH_USERNAME"),
        "EXECUTION_CONSOLE_AUTH_PASSWORD_HASH": os.environ.get("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH"),
        "EXECUTION_CONSOLE_SESSION_SECRET": os.environ.get("EXECUTION_CONSOLE_SESSION_SECRET"),
    }
    os.environ.pop("OPENAI_API_KEY", None)
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ["ENABLE_REAL_PROVIDERS"] = "false"
    os.environ["EXECUTION_CONSOLE_AUTH_ENABLED"] = "false"
    os.environ.pop("EXECUTION_CONSOLE_AUTH_USERNAME", None)
    os.environ.pop("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH", None)
    os.environ.pop("EXECUTION_CONSOLE_SESSION_SECRET", None)

    try:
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
                auth_status = client.get("/auth/status")
                auth_body = auth_status.json() if auth_status.status_code == 200 else {}
                ok &= _check(
                    "GET /auth/status (default auth disabled)",
                    auth_status.status_code == 200
                    and auth_body.get("auth_enabled") is False
                    and auth_body.get("authenticated") is True,
                    detail=f"status={auth_status.status_code}, body={auth_status.text}",
                )
                preflight = client.get("/ops/preflight")
                preflight_body = preflight.json() if preflight.status_code == 200 else {}
                ok &= _check(
                    "GET /ops/preflight (default mode)",
                    preflight.status_code == 200
                    and preflight_body.get("checks", {}).get("auth_enabled") is False
                    and isinstance(preflight_body.get("warnings"), list),
                    detail=f"status={preflight.status_code}, body={preflight.text}",
                )

                _cors_settings = get_settings()
                print(
                    "INFO: CORS allow_origins (from get_settings, diagnostic): "
                    + repr(_cors_settings.cors_origins)
                )

                providers = client.get("/providers")
                prov_json = providers.json() if providers.status_code == 200 else []
                prov_by_id = {p.get("provider_id"): p for p in prov_json} if isinstance(prov_json, list) else {}
                prov_ids = set(prov_by_id.keys())
                mock_ids = {
                    "mock_chatgpt",
                    "mock_claude",
                    "mock_gemini",
                    "mock_architect",
                    "mock_dev_critic",
                    "mock_implementer",
                    "mock_faulty",
                }
                mocks_ok = all(
                    prov_by_id.get(mid, {}).get("requires_external_network") is False
                    and prov_by_id.get(mid, {}).get("provider_type") == "mock"
                    and prov_by_id.get(mid, {}).get("enabled") is True
                    for mid in mock_ids
                    if mid in prov_by_id
                )
                openai_cap = prov_by_id.get("openai_responses") or {}
                anth_cap = prov_by_id.get("anthropic_messages") or {}
                ok &= _check(
                    "GET /providers (mocks + real entries, real disabled without keys)",
                    providers.status_code == 200
                    and mock_ids.issubset(prov_ids)
                    and "openai_responses" in prov_ids
                    and "anthropic_messages" in prov_ids
                    and mocks_ok
                    and openai_cap.get("enabled") is False
                    and anth_cap.get("enabled") is False
                    and openai_cap.get("requires_external_network") is True
                    and anth_cap.get("requires_external_network") is True
                    and bool(openai_cap.get("disabled_reason"))
                    and bool(anth_cap.get("disabled_reason")),
                    detail=f"status={providers.status_code}, body={providers.text}",
                )

                readiness = client.get("/providers/readiness")
                rbody = readiness.json() if readiness.status_code == 200 else {}
                rprovs = rbody.get("providers") if isinstance(rbody.get("providers"), list) else []
                rids = {p.get("provider_id") for p in rprovs}
                ro = next((p for p in rprovs if p.get("provider_id") == "openai_responses"), {})
                ra = next((p for p in rprovs if p.get("provider_id") == "anthropic_messages"), {})
                ok &= _check(
                    "GET /providers/readiness (real providers off without keys)",
                    readiness.status_code == 200
                    and rbody.get("real_providers_enabled") is False
                    and rbody.get("can_run_real_smoke") is False
                    and rids == {"openai_responses", "anthropic_messages"}
                    and ro.get("enabled") is False
                    and ra.get("enabled") is False,
                    detail=f"status={readiness.status_code}, body={readiness.text}",
                )
                smoke_block = client.post(
                    "/providers/smoke-test",
                    json={
                        "selected_providers": ["openai_responses"],
                        "external_provider_confirmation": False,
                    },
                )
                det = smoke_block.json().get("detail") if smoke_block.status_code == 400 else ""
                ok &= _check(
                    "POST /providers/smoke-test blocked without confirmation",
                    smoke_block.status_code == 400 and "external_provider_confirmation_required" in (det or ""),
                    detail=f"status={smoke_block.status_code}, body={smoke_block.text}",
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
                        "selected_providers": ["mock_chatgpt", "mock_claude", "mock_gemini"],
                        "provider_roles": {
                            "mock_chatgpt": "researcher",
                            "mock_claude": "critic",
                            "mock_gemini": "synthesizer",
                        },
                    },
                )
                fan_json = fanout.json() if fanout.status_code == 200 else {}
                ok &= _check(
                    "POST /runs/{run_id}/fanout",
                    fanout.status_code == 200
                    and len(fan_json.get("provider_runs", [])) == 3
                    and all(r.get("status") == "success" for r in fan_json.get("provider_runs", [])),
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
                    and syn.get("evidence_quality", "").startswith("Merged from the selected models"),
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
                    and "mock_chatgpt" in md_text,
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

                root_conv = create_run.json().get("conversation_id") or run_id
                fu = client.post(
                    f"/runs/{run_id}/follow-up",
                    json={"message": "Follow-up: I travel often and need long battery life."},
                )
                fu_body = fu.json() if fu.status_code == 200 else {}
                fu_id = fu_body.get("id") or ""
                fu_out = ""
                if fu.status_code == 200:
                    fu_fan = client.post(
                        f"/runs/{fu_id}/fanout",
                        json={
                            "selected_providers": ["mock_chatgpt"],
                            "provider_roles": {"mock_chatgpt": "researcher"},
                        },
                    )
                    if fu_fan.status_code == 200:
                        prs = fu_fan.json().get("provider_runs") or []
                        fu_out = (prs[0].get("output") or "").lower() if prs else ""
                ok &= _check(
                    "POST /runs/{run_id}/follow-up and fanout with continuity",
                    fu.status_code == 200
                    and bool(fu_id)
                    and fu_body.get("parent_run_id") == run_id
                    and fu_body.get("conversation_id") == root_conv
                    and "travel" in fu_out
                    and "battery" in fu_out
                    and "run type:" not in fu_out
                    and "reframe this ask" not in fu_out,
                    detail=f"status={fu.status_code}, body={fu.text}",
                )
                th = client.get(f"/runs/{fu_id}/conversation-thread") if fu_id else None
                th_json = th.json() if th and th.status_code == 200 else {}
                ok &= _check(
                    "GET /runs/{id}/conversation-thread",
                    (th.status_code == 200 if th else False)
                    and len(th_json.get("turns", [])) == 2,
                    detail=f"status={th.status_code if th else 0}, body={th.text if th else ''}",
                )

                lap = client.post(
                    "/runs",
                    json={
                        "raw_ask": "best laptops under $2000",
                        "run_type": "research",
                        "sensitivity": "project-related",
                    },
                )
                lap_id = lap.json().get("id") if lap.status_code == 200 else ""
                if lap_id:
                    client.post(f"/runs/{lap_id}/reframe")
                    client.post(
                        f"/runs/{lap_id}/fanout",
                        json={
                            "selected_providers": [
                                "mock_chatgpt",
                                "mock_claude",
                                "mock_gemini",
                            ],
                            "provider_roles": {
                                "mock_chatgpt": "researcher",
                                "mock_claude": "critic",
                                "mock_gemini": "synthesizer",
                            },
                        },
                    )
                lap_fu = (
                    client.post(
                        f"/runs/{lap_id}/follow-up",
                        json={"message": "I mostly code and travel; which should I pick?"},
                    )
                    if lap_id
                    else None
                )
                lap_fu_id = lap_fu.json().get("id") if lap_fu and lap_fu.status_code == 200 else ""
                lap_fu_text = ""
                lap_syn_text = ""
                if lap_fu_id:
                    client.post(f"/runs/{lap_fu_id}/reframe")
                    lap_fan = client.post(
                        f"/runs/{lap_fu_id}/fanout",
                        json={
                            "selected_providers": [
                                "mock_chatgpt",
                                "mock_claude",
                                "mock_gemini",
                            ],
                            "provider_roles": {
                                "mock_chatgpt": "researcher",
                                "mock_claude": "critic",
                                "mock_gemini": "synthesizer",
                            },
                        },
                    )
                    if lap_fan.status_code == 200:
                        lap_fu_text = " ".join(
                            (r.get("output") or "").lower()
                            for r in (lap_fan.json().get("provider_runs") or [])
                        )
                    lap_syn = client.post(f"/runs/{lap_fu_id}/synthesize", json={})
                    if lap_syn.status_code == 200:
                        lap_syn_text = (lap_syn.json().get("best_answer") or "").lower()
                ok &= _check(
                    "laptop follow-up fanout stays laptop-specific (mock)",
                    bool(lap_id)
                    and bool(lap_fu_id)
                    and "laptop" in lap_fu_text
                    and "battery" in lap_fu_text
                    and "ram" in lap_fu_text
                    and "code" in lap_fu_text
                    and ("travel" in lap_fu_text or "portable" in lap_fu_text)
                    and "stakeholders" not in lap_fu_text
                    and "time-boxed experiment" not in lap_fu_text
                    and "run type:" not in lap_fu_text
                    and "reframe this ask" not in lap_fu_text,
                    detail=f"lap={lap.status_code if lap else 0}, fu={lap_fu_id!r}",
                )
                ok &= _check(
                    "laptop follow-up synthesis stays laptop-specific (mock)",
                    bool(lap_fu_id)
                    and "laptop" in lap_syn_text
                    and "code" in lap_syn_text
                    and "travel" in lap_syn_text
                    and "stakeholders" not in lap_syn_text
                    and "weigh the angles below together" not in lap_syn_text
                    and "run type:" not in lap_syn_text
                    and "reframe this ask" not in lap_syn_text,
                    detail=f"syn snippet={lap_syn_text[:200]!r}",
                )

                sens_create = client.post(
                    "/runs",
                    json={
                        "raw_ask": "Verifier sensitive policy: external fanout must require explicit confirmation.",
                        "run_type": "implementation",
                        "sensitivity": "sensitive",
                    },
                )
                sens_id = sens_create.json().get("id") if sens_create.status_code == 200 else ""
                ok &= _check(
                    "POST /runs (sensitive, for provider policy)",
                    sens_create.status_code == 200 and bool(sens_id),
                    detail=f"status={sens_create.status_code}, body={sens_create.text}",
                )

                sens_reframe = client.post(f"/runs/{sens_id}/reframe")
                ok &= _check(
                    "POST /runs/{sensitive}/reframe",
                    sens_reframe.status_code == 200,
                    detail=f"status={sens_reframe.status_code}, body={sens_reframe.text}",
                )

                policy = client.post(
                    f"/runs/{sens_id}/provider-policy",
                    json={"selected_providers": ["mock_architect", "openai_responses"]},
                )
                policy_body = policy.json() if policy.status_code == 200 else {}
                dec_map = {d.get("provider_id"): d for d in policy_body.get("decisions", [])}
                openai_pol = dec_map.get("openai_responses") or {}
                mock_pol = dec_map.get("mock_architect") or {}
                ok &= _check(
                    "POST /runs/{id}/provider-policy (sensitive: external requires confirmation, high warning)",
                    policy.status_code == 200
                    and mock_pol.get("requires_confirmation") is False
                    and openai_pol.get("requires_confirmation") is True
                    and openai_pol.get("warning_level") == "high"
                    and policy_body.get("requires_any_confirmation") is True,
                    detail=f"status={policy.status_code}, body={policy.text}",
                )

                class _VerifyBlockedFakeResponses:
                    def create(self, **kwargs):
                        raise AssertionError("OpenAI must not be invoked when confirmation is missing")

                class _VerifyBlockedFakeOpenAI:
                    def __init__(self, **kwargs):
                        _ = kwargs
                        self.responses = _VerifyBlockedFakeResponses()

                with mock.patch.dict(
                    os.environ,
                    {"ENABLE_REAL_PROVIDERS": "true", "OPENAI_API_KEY": "sk-verify-fake"},
                    clear=False,
                ):
                    with mock.patch(
                        "app.providers.openai_provider.openai.OpenAI",
                        _VerifyBlockedFakeOpenAI,
                    ):
                        blocked_fan = client.post(
                            f"/runs/{sens_id}/fanout",
                            json={
                                "selected_providers": ["openai_responses"],
                                "provider_roles": {"openai_responses": "architect"},
                                "external_provider_confirmation": False,
                            },
                        )
                blocked_pr = (
                    blocked_fan.json().get("provider_runs", [{}])[0]
                    if blocked_fan.status_code == 200
                    else {}
                )
                blocked_err = blocked_pr.get("error") or ""
                ok &= _check(
                    "POST /runs/{sensitive}/fanout blocks external without confirmation",
                    blocked_fan.status_code == 200
                    and blocked_pr.get("status") == "error"
                    and "external_provider_blocked:" in blocked_err
                    and "sensitive" in blocked_err,
                    detail=f"status={blocked_fan.status_code}, body={blocked_fan.text}",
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

                review = client.get(f"/runs/{run_id}/review")
                rev_body = review.json() if review.status_code == 200 else {}
                ok &= _check(
                    "GET /runs/{run_id}/review",
                    review.status_code == 200
                    and rev_body.get("run", {}).get("id") == run_id
                    and rev_body.get("recommended_completion_type")
                    and isinstance(rev_body.get("missing_items"), list),
                    detail=f"status={review.status_code}, body={review.text}",
                )

                complete_run = client.post(
                    f"/runs/{run_id}/complete",
                    json={
                        "decision_record": {
                            "compressed_output_type": "implementation_task",
                            "reason": "Verifier: close run with explicit decision record.",
                            "confidence": "high",
                            "next_action": "Continue local iteration",
                        }
                    },
                )
                comp_body = complete_run.json() if complete_run.status_code == 200 else {}
                ok &= _check(
                    "POST /runs/{run_id}/complete",
                    complete_run.status_code == 200
                    and comp_body.get("run", {}).get("completion_status") == "completed"
                    and comp_body.get("created_artifact_id"),
                    detail=f"status={complete_run.status_code}, body={complete_run.text}",
                )

                complete_again = client.post(
                    f"/runs/{run_id}/complete",
                    json={
                        "decision_record": {
                            "compressed_output_type": "decision",
                            "reason": "Should be blocked for closed run.",
                            "confidence": "low",
                            "next_action": "No-op",
                        }
                    },
                )
                detail_again = complete_again.json().get("detail", "") if complete_again.status_code != 200 else ""
                ok &= _check(
                    "second completion blocked for closed run",
                    complete_again.status_code == 409 and "already closed" in detail_again,
                    detail=f"status={complete_again.status_code}, body={complete_again.text}",
                )

                arts_after = client.get(f"/runs/{run_id}/artifacts")
                arts_list = arts_after.json() if arts_after.status_code == 200 else []
                ok &= _check(
                    "decision_record artifact exists after complete",
                    arts_after.status_code == 200
                    and any(a.get("artifact_type") == "decision_record" for a in arts_list),
                    detail=f"status={arts_after.status_code}, body={arts_after.text}",
                )

                md_final = client.get(f"/runs/{run_id}/export/markdown")
                md_final_text = md_final.json().get("content_markdown", "") if md_final.status_code == 200 else ""
                ok &= _check(
                    "GET /runs/{run_id}/export/markdown includes Decision Records and Completion",
                    md_final.status_code == 200
                    and "## Decision Records" in md_final_text
                    and "## Completion" in md_final_text
                    and "completed" in md_final_text.lower(),
                    detail=f"status={md_final.status_code}, body={md_final.text}",
                )

                json_final = client.get(f"/runs/{run_id}/export/json")
                jf = json_final.json() if json_final.status_code == 200 else {}
                jf_content = jf.get("content") or {}
                ok &= _check(
                    "GET /runs/{run_id}/export/json includes decision_records",
                    json_final.status_code == 200
                    and "decision_records" in jf_content
                    and len(jf_content.get("decision_records", [])) >= 1
                    and jf_content.get("run", {}).get("completion_status") == "completed",
                    detail=f"status={json_final.status_code}, body={json_final.text}",
                )

            os.environ.pop("EXECUTION_CONSOLE_DB_PATH", None)

            if not ok:
                print("FAIL: backend verification failed")
                return 1

            print("PASS: backend verification complete")
            return 0
    finally:
        for key, val in env_snapshot.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val


if __name__ == "__main__":
    code = main()
    if code == 0:
        _optional_real_provider_smoke()
    sys.exit(code)
