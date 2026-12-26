from __future__ import annotations

import asyncio
import threading
import time

import pytest

from app.providers import local_provider


@pytest.fixture
def fixture_runtime(client, monkeypatch):
    calls = []
    async def fake(state, method, path, payload=None, *, total):
        if method == "GET":
            return {"models":[{"model":"alpha:1b"},{"model":"beta:1b"}]}
        if path == "/api/show":
            return {"capabilities":["completion"]}
        prompt=payload["messages"][1]["content"]
        model=payload["model"]
        calls.append((model,prompt))
        if prompt.startswith("You are reviewing"):
            text=f"REVIEW-{model}"
        elif prompt.startswith("Synthesize the independent"):
            text=f"SYNTHESIS-{model}"
        else:
            text=f"ANSWER-{model}"
        return {"message":{"content":text}, "prompt_eval_count":11,"eval_count":7}
    monkeypatch.setattr(local_provider,"_request_json",fake)
    state=client.post("/local-models/discover").json()
    return [m["provider_id"] for m in state["models"]],calls


def new_run(client, sensitivity="project-related"):
    res=client.post("/runs",json={"raw_ask":"Synthetic evidence question","run_type":"research","sensitivity":sensitivity})
    assert res.status_code == 200
    return res.json()["id"]


def act(client,rid,ids,**kwargs):
    return client.post(f"/runs/{rid}/orchestrate",json={"selected_providers":ids,"synthesizer_provider_id":ids[0],**kwargs})


def test_independent_and_manual_discussion_synthesis(client,fixture_runtime):
    ids,calls=fixture_runtime
    rid=new_run(client,"sensitive")
    initial=act(client,rid,ids,mode="independent")
    assert initial.status_code==200
    assert initial.json()["round_count"]==0 and not initial.json()["messages"]
    assert len(calls)==2
    assert all("ANSWER-" not in prompt for _,prompt in calls)
    direct=act(client,rid,ids,action="synthesize")
    assert direct.status_code==200
    assert direct.json()["messages"][-1]["phase"]=="synthesis"
    assert "ANSWER-alpha:1b" in calls[-1][1] and "ANSWER-beta:1b" in calls[-1][1]
    review=act(client,rid,ids,action="discuss",max_rounds=2)
    assert review.status_code==200 and review.json()["round_count"]==1
    assert all("ANSWER-alpha:1b" in prompt and "ANSWER-beta:1b" in prompt for _,prompt in calls[-2:])
    again=act(client,rid,ids,action="discuss",max_rounds=2)
    assert again.status_code==200 and again.json()["round_count"]==2
    assert all("REVIEW-alpha:1b" in prompt and "REVIEW-beta:1b" in prompt for _,prompt in calls[-2:])
    limited=act(client,rid,ids,action="discuss",max_rounds=2)
    assert limited.status_code==409
    final=act(client,rid,ids,action="synthesize")
    assert final.status_code==200 and final.json()["messages"][-1]["output"].startswith("SYNTHESIS-")
    assert "REVIEW-alpha:1b" in calls[-1][1] and "REVIEW-beta:1b" in calls[-1][1]
    assert all(m["input_tokens"]==11 and m["output_tokens"]==7 for m in final.json()["messages"])
    assert client.get(f"/runs/{rid}/deliberation").json()==final.json()
    metrics=client.get("/ops/monitor").json()
    assert metrics["storage_ok"] and metrics["local_runtime"]["connected"] and metrics["active_runs"]==0
    assert sum(p["calls"] for p in metrics["providers"])==8
    assert sum(p["input_tokens"] for p in metrics["providers"])==88
    assert all(p["estimated_cost_usd"]==0.0 for p in metrics["providers"])
    # A follow-up retains prior synthesis context, without a new conversation.
    child=client.post(f"/runs/{rid}/follow-up",json={"message":"What about now?"}).json()["id"]
    assert act(client,child,ids,mode="independent").status_code==200
    assert "Earlier synthesis" in calls[-1][1]


@pytest.mark.parametrize("mode,count,phases",[("discussion",4,["peer_review","peer_review"]),("consensus",5,["peer_review","peer_review","synthesis"])])
def test_automatic_modes(client,fixture_runtime,mode,count,phases):
    ids,calls=fixture_runtime
    rid=new_run(client)
    res=act(client,rid,ids,mode=mode)
    assert res.status_code==200
    assert len(calls)==count
    assert [m["phase"] for m in res.json()["messages"]]==phases
    assert res.json()["round_count"]==1


def test_concurrency_bounded_and_timeout(client,monkeypatch):
    active=0;peak=0
    async def fake(state,method,path,payload=None,*,total):
        nonlocal active,peak
        if method=="GET":
            return {"models":[{"model":"alpha:1b"},{"model":"beta:1b"}]}
        if path == "/api/show":
            return {"capabilities":["completion"]}
        active+=1;peak=max(peak,active)
        try:
            await asyncio.sleep(.16)
            return {"message":{"content":"Synthetic answer"}}
        finally:
            active-=1
    monkeypatch.setattr(local_provider,"_request_json",fake)
    ids=[m["provider_id"] for m in client.post("/local-models/discover").json()["models"]]
    rid=new_run(client)
    assert act(client,rid,ids,concurrency=1,timeout_seconds=1).status_code==200
    assert peak==1
    rid=new_run(client);peak=0
    assert act(client,rid,ids,concurrency=2,timeout_seconds=1).status_code==200
    assert peak==2
    rid=new_run(client)
    assert act(client,rid,ids,concurrency=2,timeout_seconds=.05).status_code==200
    replies=client.get(f"/runs/{rid}/provider-runs").json()
    assert all(r["status"]=="timeout" for r in replies)
    assert sum(e["stage"]=="timeout" for e in client.get(f"/runs/{rid}/activity").json()["events"])==2


def test_cancel_active_room_prevents_queued_calls(client,monkeypatch):
    began=threading.Event(); calls=[]
    async def fake(state,method,path,payload=None,*,total):
        if method=="GET":
            return {"models":[{"model":"alpha:1b"},{"model":"beta:1b"}]}
        if path == "/api/show":
            return {"capabilities":["completion"]}
        calls.append(payload["model"]);began.set()
        await asyncio.sleep(10)
        return {"message":{"content":"should not persist"}}
    monkeypatch.setattr(local_provider,"_request_json",fake)
    ids=[m["provider_id"] for m in client.post("/local-models/discover").json()["models"]]
    rid=new_run(client); result=[]
    worker=threading.Thread(target=lambda:result.append(act(client,rid,ids,mode="consensus",concurrency=1,timeout_seconds=20)))
    worker.start()
    try:
        assert began.wait(2)
        assert client.get(f"/runs/{rid}/deliberation").json()["active"]
        assert client.post(f"/runs/{rid}/cancel").json()["cancelled"]
    finally:
        worker.join(4)
    assert result and result[0].status_code==200
    assert result[0].json()["cancelled"] and not result[0].json()["active"]
    assert result[0].json()["messages"]==[]
    assert len(calls)==1
    assert all(r["status"]=="cancelled" for r in client.get(f"/runs/{rid}/provider-runs").json())


def test_orchestration_retains_external_consent_boundary(client,monkeypatch):
    monkeypatch.setenv("ENABLE_REAL_PROVIDERS","true")
    monkeypatch.setenv("OPENAI_API_KEY","synthetic-only")
    calls=[]
    class Fake:
        def __init__(self,**kwargs):
            calls.append("constructed")
            raise AssertionError("must not call SDK")
    monkeypatch.setattr("app.providers.openai_provider.openai.OpenAI",Fake)
    rid=new_run(client,"sensitive")
    child=client.post(f"/runs/{rid}/follow-up",json={"message":"A shareable follow-up","sensitivity":"shareable"}).json()["id"]
    denied=act(client,child,["mock_claude","openai_responses"],mode="consensus")
    assert denied.status_code==403
    assert calls==[]
    assert client.get(f"/runs/{child}/provider-runs").json()==[]


def test_default_parallel_dispatch_and_failed_participant_does_not_stop_room(client, monkeypatch):
    """A three-model barrier fails if the app serializes initial model calls."""
    entered = set()
    calls = []
    gate = asyncio.Event()
    async def fake(state, method, path, payload=None, *, total):
        if method == "GET":
            return {"models": [{"model": f"{name}:1b"} for name in ("alpha", "beta", "gamma")]}
        if path == "/api/show":
            return {"capabilities": ["completion"]}
        name = payload["model"]
        prompt = payload["messages"][1]["content"]
        calls.append((name, prompt))
        if prompt.startswith("You are reviewing") or prompt.startswith("Synthesize the independent"):
            return {"message": {"content": f"Result from {name}"}}
        entered.add(name)
        if len(entered) == 3:
            gate.set()
        await asyncio.wait_for(gate.wait(), timeout=1)
        if name == "alpha:1b":
            raise local_provider._local_http_failure(500, b'{"error":"runner out of memory; PRIVATE_RUNTIME_DETAIL"}')
        return {"message": {"content": f"Answer from {name}"}}
    monkeypatch.setattr(local_provider,"_request_json",fake)
    ids=[m["provider_id"] for m in client.post("/local-models/discover").json()["models"]]
    rid=new_run(client)
    response=act(client,rid,ids,mode="consensus")
    assert response.status_code == 200
    assert len(entered) == 3
    replies=client.get(f"/runs/{rid}/provider-runs").json()
    assert [r["status"] for r in replies].count("success")==2
    assert len(response.json()["messages"]) == 3
    assert response.json()["messages"][-1]["phase"] == "synthesis"
    assert response.json()["messages"][-1]["provider_id"] == ids[1]
    assert len(calls) == 6
    events=client.get(f"/runs/{rid}/activity").json()["events"]
    first_terminal = next(i for i,event in enumerate(events) if event["stage"] in ("succeeded","failed"))
    assert sum(event["stage"]=="running" for event in events[:first_terminal])==3
    failure=next(event for event in events if event["stage"]=="failed")
    assert "HTTP 500" in failure["detail"] and "insufficient memory" in failure["detail"]
    assert "PRIVATE_RUNTIME_DETAIL" not in str(events) and "PRIVATE_RUNTIME_DETAIL" not in str(replies)
