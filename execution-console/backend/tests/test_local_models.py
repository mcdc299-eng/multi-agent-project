"""Local-first provider integration with synthetic runtime responses; no cloud requests."""
from __future__ import annotations

import asyncio
import threading
import time

import httpx
import pytest
from app.providers import local_provider


@pytest.mark.parametrize("url", [
    "https://127.0.0.1:11434", "http://10.0.0.1:11434", "http://evil.test:11434",
    "http://127.0.0.1.evil.test:11434", "http://127.0.0.1:11434@evil.test",
    "http://localhost:11434/../anything", "http://localhost:11434?x=y",
    "http://localhost:11434#part", "http://localhost", "http://169.254.169.254:80",
])
def test_reject_nonlocal_or_ambiguous_endpoint(client, url):
    r = client.put("/local-models/settings", json={"backend": "ollama", "base_url": url})
    assert r.status_code == 400


def _fake_ollama(monkeypatch):
    requests = []
    async def fake(state, method, path, payload=None, *, total):
        requests.append((state.backend, method, path, payload))
        if path == "/api/tags":
            return {"models": [
                {"model": "qwen3:8b"}, {"name": "llama3.2:3b"},
                {"name": "gemma4:cloud"}, {"name": "all-minilm:latest"}, {"name": "custom-vector:latest"}, {"name": "remote-alias", "remote_host": "https://ollama.com"},
            ]}
        if path == "/api/show":
            return {"capabilities": ["embedding"] if payload["model"] == "custom-vector:latest" else ["completion"]}
        assert path == "/api/chat"
        return {"message": {"content": "<think>DO_NOT_DISPLAY_PRIVATE_TRACE</think>Local final answer", "thinking": "DO_NOT_DISPLAY_SEPARATE_TRACE"}}
    monkeypatch.setattr(local_provider, "_request_json", fake)
    return requests


def _run(client, sensitivity="sensitive"):
    r = client.post("/runs", json={"raw_ask": "Synthetic local question", "run_type": "implementation", "sensitivity": sensitivity})
    assert r.status_code == 200
    return r.json()["id"]


def test_ollama_discovery_persistence_test_and_fanout(client, monkeypatch):
    requests = _fake_ollama(monkeypatch)
    state = client.get("/local-models").json()
    assert state["connected"] is False and state["models"] == []
    r = client.put("/local-models/settings", json={"backend": "ollama", "base_url": "http://localhost:11434/"})
    assert r.json()["base_url"] == "http://127.0.0.1:11434"
    state = client.post("/local-models/discover").json()
    assert state["connected"] and {m["model"] for m in state["models"]} == {"qwen3:8b", "llama3.2:3b"}
    assert client.get("/local-models").json() == state
    ids = [m["provider_id"] for m in state["models"]]
    caps = client.get("/providers").json()
    assert {c["provider_id"] for c in caps if c["provider_type"] == "local_private"} == set(ids)
    assert all(not c["enabled"] for c in caps if c["requires_external_network"])
    check = client.post("/local-models/test", json={"provider_id": ids[0]}).json()
    assert check["status"] == "success" and check["output"] == "Local final answer"
    run_id = _run(client)
    policy = client.post(f"/runs/{run_id}/provider-policy", json={"selected_providers": ids}).json()
    assert not policy["requires_any_confirmation"]
    result = client.post(f"/runs/{run_id}/fanout", json={"selected_providers": ids}).json()
    assert len(result["provider_runs"]) == 2
    assert all(x["status"] == "success" and x["output"] == "Local final answer" for x in result["provider_runs"])
    events = client.get(f"/runs/{run_id}/activity").json()["events"]
    assert [e["stage"] for e in events] == ["queued", "queued", "running", "running", "succeeded", "succeeded", "fanout_complete"]
    assert all("DO_NOT_DISPLAY" not in str(e) and "Synthetic local question" not in str(e) for e in events)
    assert [p[2] for p in requests].count("/api/show") == 3
    assert [p[2] for p in requests].count("/api/chat") == 3
    assert not any(p[3] and p[3].get("model") == "all-minilm:latest" for p in requests)
    syn = client.post(f"/runs/{run_id}/synthesize").json()
    assert syn["confidence"] == "Not measured."
    assert "not additional model deliberation" in syn["best_answer"]
    assert "qwen3:8b" in syn["best_answer"]


def test_compatible_runtime_and_disconnected_model_fail_closed(client, monkeypatch):
    async def fake(state, method, path, payload=None, *, total):
        if path == "/v1/models":
            return {"data": [{"id": "local-test-model"}]}
        assert path == "/v1/chat/completions"
        assert payload["model"] == "local-test-model"
        return {"choices": [{"message": {"content": "Compatible final", "reasoning_content": "hidden"}}]}
    monkeypatch.setattr(local_provider, "_request_json", fake)
    r = client.put("/local-models/settings", json={"backend": "openai-compatible", "base_url": "http://127.0.0.1:1234/v1"})
    assert r.json()["base_url"] == "http://127.0.0.1:1234"
    state = client.post("/local-models/discover").json()
    pid = state["models"][0]["provider_id"]
    assert client.post("/local-models/test", json={"provider_id": pid}).json()["output"] == "Compatible final"
    async def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(local_provider, "_request_json", offline)
    state = client.post("/local-models/discover").json()
    assert not state["connected"] and state["models"][0]["provider_id"] == pid
    run_id = _run(client)
    result = client.post(f"/runs/{run_id}/fanout", json={"selected_providers": [pid]}).json()
    assert result["provider_runs"][0]["status"] == "error"
    assert [e["stage"] for e in client.get(f"/runs/{run_id}/activity").json()["events"]] == ["queued", "blocked", "fanout_complete"]
    # No silent fallback to a mock/cloud model; selecting a different endpoint clears selection.
    client.put("/local-models/settings", json={"backend": "ollama", "base_url": "http://127.0.0.1:11434"})
    assert client.get("/local-models").json()["models"] == []
    assert client.post("/local-models/test", json={"provider_id": pid}).json()["status"] == "error"


def test_running_activity_is_observable_before_response(client, monkeypatch):
    began = threading.Event()
    release = threading.Event()
    async def fake(state, method, path, payload=None, *, total):
        if path == "/api/tags":
            return {"models": [{"model": "fake:1b"}]}
        if path == "/api/show":
            return {"capabilities": ["completion"]}
        began.set()
        until = time.monotonic() + 3
        while not release.is_set() and time.monotonic() < until:
            await asyncio.sleep(0.02)
        return {"message": {"content": "done"}}
    monkeypatch.setattr(local_provider, "_request_json", fake)
    pid = client.post("/local-models/discover").json()["models"][0]["provider_id"]
    run_id = _run(client)
    result = []
    worker = threading.Thread(target=lambda: result.append(client.post(f"/runs/{run_id}/fanout", json={"selected_providers": [pid]})))
    worker.start()
    try:
        assert began.wait(2)
        events = client.get(f"/runs/{run_id}/activity").json()["events"]
        assert [e["stage"] for e in events] == ["queued", "running"]
    finally:
        release.set()
        worker.join(4)
    assert result and result[0].status_code == 200
    assert [e["stage"] for e in client.get(f"/runs/{run_id}/activity").json()["events"]][-2:] == ["succeeded", "fanout_complete"]


def test_actual_loopback_http_protocol_and_restart(client):
    """Exercise HTTP parsing and adapter without requiring Ollama weights or internet."""
    import json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = []
    class Fixture(BaseHTTPRequestHandler):
        def reply(self, data):
            encoded = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            seen.append(self.path)
            if self.path == "/api/tags":
                self.reply({"models": [{"model": "fixture:1b"}, {"model": "fixture:cloud"}]})
            else:
                self.send_error(404)

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(self.path)
            assert payload["model"] == "fixture:1b"
            if self.path == "/api/show":
                self.reply({"capabilities": ["completion"]})
                return
            assert payload["stream"] is False
            self.reply({"message": {"content": "Fixture final answer", "thinking": "never render"}})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        assert client.put("/local-models/settings", json={"backend": "ollama", "base_url": base}).status_code == 200
        state = client.post("/local-models/discover").json()
        assert state["connected"] and len(state["models"]) == 1
        pid = state["models"][0]["provider_id"]
        assert client.post("/local-models/test", json={"provider_id": pid}).json()["output"] == "Fixture final answer"
        rid = _run(client)
        f = client.post(f"/runs/{rid}/fanout", json={"selected_providers": [pid]}).json()
        assert f["provider_runs"][0]["output"] == "Fixture final answer"
        assert seen == ["/api/tags", "/api/show", "/api/chat", "/api/chat"]
        assert client.get("/local-models").json() == state
        assert client.get(f"/runs/{rid}/provider-runs").json()[0]["output"] == "Fixture final answer"
    finally:
        server.shutdown()
        worker.join(2)
        server.server_close()


def test_redirect_not_followed(client):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = []
    class Fixture(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/should-not-fetch")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        client.put("/local-models/settings", json={"backend": "ollama", "base_url": f"http://127.0.0.1:{server.server_address[1]}"})
        state = client.post("/local-models/discover").json()
        assert state["connected"] is False
        assert seen == ["/api/tags"]
    finally:
        server.shutdown()
        worker.join(2)
        server.server_close()


def test_old_embedding_selection_is_removed_and_never_called(client, monkeypatch):
    from app.db import get_connection
    state = local_provider.LocalState(connected=True)
    name = "all-minilm:latest"
    pid = local_provider._model_id(state, name)
    state.models = [local_provider.LocalModel(provider_id=pid, model=name, display_name=name)]
    with get_connection() as conn:
        conn.execute("INSERT INTO local_model_settings(id,state) VALUES(1,?)", (state.model_dump_json(),))
        conn.commit()
    async def never(*args, **kwargs):
        pytest.fail("Embedding-only model was invoked")
    monkeypatch.setattr(local_provider, "_request_json", never)
    assert client.get("/local-models").json()["models"] == []
    assert all(p["provider_id"] != pid for p in client.get("/providers").json())
    assert client.post("/local-models/test", json={"provider_id": pid}).json()["status"] == "error"


def test_compatible_metadata_excludes_embedding_models(client, monkeypatch):
    async def fake(state, method, path, payload=None, *, total):
        assert path == "/v1/models"
        return {"data":[{"id":"chat-model"}, {"id":"all-minilm:latest"}, {"id":"vector-only","capabilities":["embedding"]}, {"id":"ranker","type":"reranker"}]}
    monkeypatch.setattr(local_provider, "_request_json", fake)
    client.put("/local-models/settings", json={"backend":"openai-compatible","base_url":"http://127.0.0.1:1234"})
    state = client.post("/local-models/discover").json()
    assert [entry["model"] for entry in state["models"]] == ["chat-model"]


def test_real_loopback_http_error_is_safely_classified(client):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import json
    class Runtime(BaseHTTPRequestHandler):
        def reply(self, body, code=200):
            data=json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            self.reply({"models":[{"model":"fixture:1b"}]})
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/api/show":
                self.reply({"capabilities":["completion"]})
            else:
                self.reply({"error":"model runner has unexpectedly stopped PRIVATE_RUNTIME_DATA"},500)
        def log_message(self,*args):
            pass
    server=ThreadingHTTPServer(("127.0.0.1",0),Runtime)
    worker=threading.Thread(target=server.serve_forever,daemon=True)
    worker.start()
    try:
        client.put("/local-models/settings",json={"backend":"ollama","base_url":f"http://127.0.0.1:{server.server_address[1]}"})
        pid=client.post("/local-models/discover").json()["models"][0]["provider_id"]
        rid=_run(client)
        data=client.post(f"/runs/{rid}/fanout",json={"selected_providers":[pid]}).json()
        error=data["provider_runs"][0]["error"]
        assert "HTTP 500" in error and "runner stopped" in error
        activity=client.get(f"/runs/{rid}/activity").json()["events"]
        assert "runner stopped" in activity[-2]["detail"]
        assert "PRIVATE_RUNTIME_DATA" not in str(data) and "PRIVATE_RUNTIME_DATA" not in str(activity)
    finally:
        server.shutdown()
        worker.join(2)
        server.server_close()
