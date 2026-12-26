"""Local inference adapter. Only explicitly configured loopback HTTP runtimes are allowed."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field

from app.db import get_connection
from app.models import ProviderCallResult, ProviderCapability, ProviderRole
from app.services.provider_prompting import build_provider_instructions

LocalBackend = Literal["ollama", "openai-compatible"]
_MAX_RESPONSE = 2 * 1024 * 1024
_MAX_MODELS = 128
# Ollama's signed-in cloud model aliases must never be treated as local weights.
# Known embedding-only families are excluded even from older persisted settings.
_EMBEDDING_MODEL = re.compile(r"(?:^|[/])(?:all-minilm|nomic-embed[^/:]*|mxbai-embed[^/:]*|snowflake-arctic-embed[^/:]*|bge-(?:small|base|large|m3)[^/:]*|embeddinggemma[^/:]*|qwen3-embedding[^/:]*|e5-[^/:]*|gte-[^/:]*|jina-embeddings[^/:]*)(?:$|[:/])", re.IGNORECASE)
_CLOUD_MODEL = re.compile(r"(?:^|[:/._-])cloud(?:$|[:/._-])", re.IGNORECASE)


class LocalSettingsRequest(BaseModel):
    backend: LocalBackend
    base_url: str = Field(min_length=1, max_length=200)


class LocalModel(BaseModel):
    provider_id: str
    model: str
    display_name: str


class LocalState(BaseModel):
    backend: LocalBackend = "ollama"
    base_url: str = "http://127.0.0.1:11434"
    connected: bool = False
    models: list[LocalModel] = Field(default_factory=list)
    error: str | None = None


class LocalTestRequest(BaseModel):
    provider_id: str = Field(min_length=1, max_length=100)


class LocalTestResult(BaseModel):
    provider_id: str
    status: Literal["success", "error"]
    output: str | None = None
    error: str | None = None
    latency_ms: int | None = None


def normalize_base_url(value: str, backend: LocalBackend) -> str:
    try:
        u = urlsplit(value.strip())
        if u.scheme != "http" or u.username is not None or u.password is not None:
            raise ValueError
        if u.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError
        if u.query or u.fragment or u.path not in (("", "/") if backend == "ollama" else ("", "/", "/v1", "/v1/")):
            raise ValueError
        # Canonicalize localhost without DNS; no network hostnames, proxies or redirects.
        host = "[::1]" if u.hostname == "::1" else "127.0.0.1"
        port = u.port
        if port is None or not 1 <= port <= 65535:
            raise ValueError
        return f"http://{host}:{port}"
    except (ValueError, TypeError):
        raise ValueError("Use an explicit local HTTP endpoint, such as http://127.0.0.1:11434 (Ollama) or http://127.0.0.1:1234 (OpenAI-compatible). Remote hosts and credentials are not supported.") from None


def _safe_model(name: Any) -> bool:
    return (
        isinstance(name, str) and 0 < len(name) <= 200 and name == name.strip()
        and all(ord(c) >= 32 and ord(c) != 127 for c in name)
        and not _CLOUD_MODEL.search(name) and not _EMBEDDING_MODEL.search(name)
    )


def _model_id(state: LocalState, name: str) -> str:
    value = f"{state.backend}\0{state.base_url}\0{name}"
    return "local_" + hashlib.sha256(value.encode()).hexdigest()[:32]


def get_local_state() -> LocalState:
    with get_connection() as conn:
        row = conn.execute("SELECT state FROM local_model_settings WHERE id=1").fetchone()
    if not row:
        return LocalState()
    state = LocalState.model_validate_json(row["state"])
    # Revalidate stored settings in case the database was edited outside the app.
    state.base_url = normalize_base_url(state.base_url, state.backend)
    state.models = [entry for entry in state.models if _safe_model(entry.model) and entry.provider_id == _model_id(state, entry.model)]
    return state


def save_local_settings(payload: LocalSettingsRequest) -> LocalState:
    state = LocalState(backend=payload.backend, base_url=normalize_base_url(payload.base_url, payload.backend))
    with get_connection() as conn:
        conn.execute("INSERT INTO local_model_settings(id,state) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state", (state.model_dump_json(),))
        conn.commit()
    return state


def _record_discovery(initial: LocalState, state: LocalState) -> LocalState:
    # Prevent an in-flight discovery from overwriting another settings change.
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT state FROM local_model_settings WHERE id=1").fetchone()
        current = LocalState.model_validate_json(row["state"]) if row else LocalState()
        if (current.backend, current.base_url) != (initial.backend, initial.base_url):
            conn.rollback()
            return get_local_state()
        conn.execute("INSERT INTO local_model_settings(id,state) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state", (state.model_dump_json(),))
        conn.commit()
    return state


class LocalRuntimeFailure(ValueError):
    """Bounded, sanitized failure classification. Never exposes runtime response bodies."""


def _local_http_failure(status: int, data: bytes) -> LocalRuntimeFailure:
    try:
        body = json.loads(data)
        error = body.get("error", "") if isinstance(body, dict) else ""
        if isinstance(error, dict):
            error = error.get("message", "")
        message = error.lower() if isinstance(error, str) else ""
    except (ValueError, TypeError, UnicodeError):
        message = ""
    if any(phrase in message for phrase in ("out of memory", "not enough memory", "insufficient memory", "requires more system memory", "unable to allocate", "failed to allocate", "cuda oom")):
        explanation = "local runtime reported insufficient memory; try a smaller model or reduce concurrent calls"
    elif status == 404:
        explanation = "local runtime could not find the model or chat endpoint; refresh models and test its connection"
    elif status == 429 or status == 503:
        explanation = "local runtime is busy or unavailable; retry or reduce concurrent calls"
    elif any(phrase in message for phrase in ("runner process has terminated", "runner process terminated", "runner process unexpectedly", "runner exited", "model runner has unexpectedly stopped")):
        explanation = "local runtime reported a model runner stopped; check its logs and available memory"
    elif "does not support chat" in message or "does not support completion" in message:
        explanation = "local runtime reports this model cannot generate chat replies; refresh models"
    else:
        explanation = "local runtime rejected or failed the request; inspect runtime logs"
    return LocalRuntimeFailure(f"HTTP {status}: {explanation}")


async def _request_json(state: LocalState, method: str, path: str, payload: dict | None = None, *, total: float) -> dict:
    base = normalize_base_url(state.base_url, state.backend)
    # Paths are internal constants. Never follow redirects, forward credentials, or honor proxy env.
    async with asyncio.timeout(total):
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(total, connect=3.0)) as client:
            async with client.stream(method, base + path, json=payload) as response:
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(data) + len(chunk) > _MAX_RESPONSE:
                        raise ValueError("Local runtime response exceeded limit")
                    data.extend(chunk)
                if not response.is_success:
                    raise _local_http_failure(response.status_code, bytes(data))
    obj = json.loads(data)
    if not isinstance(obj, dict):
        raise ValueError("Invalid local runtime response")
    return obj


def _supports_chat_metadata(item: dict) -> bool:
    """Explicit capability metadata takes precedence; old servers may omit it."""
    capabilities = item.get("capabilities")
    if isinstance(capabilities, list) and capabilities:
        return any(cap in ("completion", "chat", "text-generation") for cap in capabilities)
    details = item.get("details") or {}
    if isinstance(details, dict):
        family = str(details.get("family", "")).lower()
        if family in {"bert", "nomic-bert", "nomic_bert", "xlm-roberta", "modernbert"}:
            return False
    task = item.get("task") or item.get("type")
    return task not in ("embedding", "embeddings", "text-embedding", "rerank", "reranker")


def _extract_models(state: LocalState, body: dict) -> list[LocalModel]:
    entries = body.get("models" if state.backend == "ollama" else "data")
    if not isinstance(entries, list):
        raise ValueError("Local runtime did not return a model list")
    found: dict[str, LocalModel] = {}
    for item in entries[:1024]:
        if not isinstance(item, dict):
            continue
        if item.get("remote_model") or item.get("remote_host"):
            continue
        name = (item.get("model") or item.get("name")) if state.backend == "ollama" else item.get("id")
        if _safe_model(name) and _supports_chat_metadata(item):
            pid = _model_id(state, name)
            found[pid] = LocalModel(provider_id=pid, model=name, display_name=name)
            if len(found) >= _MAX_MODELS:
                break
    return sorted(found.values(), key=lambda model: model.model.lower())


async def discover_local_models() -> LocalState:
    initial = get_local_state()
    state = initial.model_copy(deep=True)
    try:
        body = await _request_json(state, "GET", "/api/tags" if state.backend == "ollama" else "/v1/models", total=5.0)
        candidates = _extract_models(state, body)
        if state.backend == "ollama":
            # /api/tags lists all installed models, including embeddings. /api/show
            # exposes completion capability without loading weights or sending prompts.
            # Bound simultaneous metadata requests and overall discovery time.
            gate = asyncio.Semaphore(8)
            async def verify(entry: LocalModel) -> LocalModel | None:
                async with gate:
                    try:
                        info = await _request_json(state, "POST", "/api/show", {"model": entry.model}, total=2.0)
                    except (httpx.HTTPError, TimeoutError, ValueError):
                        return None  # unavailable: do not advertise an unverified model
                    if info.get("remote_model") or info.get("remote_host"):
                        return None
                    return entry if _supports_chat_metadata(info) else None
            tasks = [asyncio.create_task(verify(entry)) for entry in candidates]
            try:
                done, pending = await asyncio.wait(tasks, timeout=10.0) if tasks else (set(), set())
                verified = [task.result() for task in tasks if task in done]
                state.models = [entry for entry in verified if entry is not None]
            finally:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        else:
            # OpenAI-compatible /v1/models has no standard capabilities field.
            # Use provided metadata and known exclusions; connection test remains available.
            state.models = candidates
        state.connected = True
        state.error = None if state.models else "Connected, but no eligible chat models were discovered. Embedding-only models are excluded; refresh after installing a chat model."
    except (httpx.HTTPError, TimeoutError, ValueError):
        state.connected = False
        state.error = "Local runtime unavailable. Start it on the configured port, then discover again."
        # Keep selected known models on transient disconnect, but mark disabled; no fallback.
    return _record_discovery(initial, state)


class LocalProvider:
    provider_type = "local_private"

    def __init__(self, state: LocalState, entry: LocalModel):
        self.state = state
        self.entry = entry
        self.provider_id = entry.provider_id
        self.model = entry.model
        self.display_name = entry.display_name

    @property
    def capabilities(self) -> ProviderCapability:
        enabled = self.state.connected and _safe_model(self.model)
        return ProviderCapability(
            provider_id=self.provider_id, display_name=self.display_name,
            provider_type="local_private", supports_streaming=False, supports_files=False,
            supports_web=False, supports_code_execution=False, requires_external_network=False,
            cost_category="free_local", configured=True, enabled=enabled,
            disabled_reason=None if enabled else "Local runtime disconnected. Discover models again.",
        )

    async def send_prompt(self, prompt: str, role: ProviderRole) -> ProviderCallResult:
        started = time.perf_counter()
        def result(output=None, error=None, input_tokens=None, output_tokens=None):
            return ProviderCallResult(output=output, error=error, latency_ms=max(1, int((time.perf_counter()-started)*1000)),
                input_tokens=input_tokens if type(input_tokens) is int and input_tokens >= 0 else None,
                output_tokens=output_tokens if type(output_tokens) is int and output_tokens >= 0 else None)
        if not self.capabilities.enabled:
            return result(error="provider_disabled: local model unavailable")
        try:
            messages = [{"role": "system", "content": build_provider_instructions(role)}, {"role": "user", "content": prompt}]
            payload: dict = {"model": self.model, "messages": messages, "stream": False}
            if self.state.backend == "ollama":
                payload["options"] = {"num_predict": 1200}
                # Only installed models discovered via the native tags endpoint; no auto-pull.
                body = await _request_json(self.state, "POST", "/api/chat", payload, total=300.0)
                text = body.get("message", {}).get("content")
                input_tokens, output_tokens = body.get("prompt_eval_count"), body.get("eval_count")
            else:
                payload["max_tokens"] = 1200
                body = await _request_json(self.state, "POST", "/v1/chat/completions", payload, total=300.0)
                text = body["choices"][0]["message"]["content"]
                usage = body.get("usage") or {}
                input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
            # Never display or persist separate thinking/reasoning fields.
            # Some compatible runtimes place explicit <think> blocks in content.
            if isinstance(text, str):
                text = re.sub(r"<think\b[^>]*>.*?</think\s*>", "", text, flags=re.IGNORECASE | re.DOTALL)
                text = re.split(r"<think\b[^>]*>", text, maxsplit=1, flags=re.IGNORECASE)[0]
            if not isinstance(text, str) or not text.strip():
                return result(error="provider_error: local model returned no final answer")
            return result(output=text.strip()[:100000], input_tokens=input_tokens, output_tokens=output_tokens)
        except LocalRuntimeFailure as error:
            return result(error=f"provider_error: {error}")
        except httpx.TimeoutException:
            return result(error="provider_error: local runtime connection or response timed out")
        except httpx.ConnectError:
            return result(error="provider_error: local runtime connection failed; check the server is running")
        except httpx.HTTPError:
            return result(error="provider_error: local runtime communication interrupted; check runtime logs")
        except TimeoutError:
            return result(error="provider_error: local runtime exceeded its request deadline")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return result(error="provider_error: local runtime returned an invalid response; check runtime logs")


def list_local_adapters() -> list[LocalProvider]:
    state = get_local_state()
    return [LocalProvider(state, entry) for entry in state.models
            if _safe_model(entry.model) and entry.provider_id == _model_id(state, entry.model)]


async def test_local_model(provider_id: str) -> LocalTestResult:
    adapter = next((a for a in list_local_adapters() if a.provider_id == provider_id), None)
    if not adapter:
        return LocalTestResult(provider_id=provider_id, status="error", error="Unknown local model. Discover installed models first.")
    try:
        response = await asyncio.wait_for(adapter.send_prompt("Reply with one short sentence confirming you are available.", "researcher"), timeout=120.0)
    except TimeoutError:
        return LocalTestResult(provider_id=provider_id, status="error", error="Local connection test timed out.")
    return LocalTestResult(provider_id=provider_id, status="error" if response.error else "success",
                           output=response.output, error=response.error, latency_ms=response.latency_ms)
