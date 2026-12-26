"""Per-run bounded asynchronous model work with explicit best-effort cancellation."""
from __future__ import annotations

import asyncio
import threading
import time
from contextlib import asynccontextmanager, contextmanager

from fastapi import HTTPException

from app.db import get_connection
from app.models import ProviderCallResult
from app.services.activity_store import record_activity

_guard = threading.Lock()
_active: dict[str, "RunControl"] = {}


class RunControl:
    def __init__(self, run_id: str):
        self.run_id = run_id
        self.cancelled = False
        self.loop = asyncio.get_running_loop()
        self.tasks: set[asyncio.Task] = set()

    def cancel(self) -> None:
        self.cancelled = True
        for task in tuple(self.tasks):
            self.loop.call_soon_threadsafe(task.cancel)


@asynccontextmanager
async def execution_scope(run_id: str):
    with _guard:
        if run_id in _active:
            raise HTTPException(409, "An action is already running for this turn.")
        # A delete can complete after the caller looked up the run but before
        # it entered scope. Re-check under the same lock used for deletion.
        with get_connection() as conn:
            if not conn.execute("SELECT 1 FROM runs WHERE id=?", (run_id,)).fetchone():
                raise HTTPException(404, "Run not found")
        ctl = RunControl(run_id)
        _active[run_id] = ctl
    try:
        _save_cancelled(run_id, False)
        yield ctl
    finally:
        with _guard:
            try:
                _save_cancelled(run_id, ctl.cancelled)
            finally:
                _active.pop(run_id, None)


@contextmanager
def deletion_guard():
    """Keep execution scope registration/finalization atomic with deletion."""
    with _guard:
        yield frozenset(_active)


def _save_cancelled(run_id: str, value: bool):
    with get_connection() as conn:
        conn.execute("INSERT INTO run_execution_state(run_id,cancelled) VALUES (?,?) ON CONFLICT(run_id) DO UPDATE SET cancelled=excluded.cancelled", (run_id, int(value)))
        conn.commit()


def is_active(run_id: str) -> bool:
    with _guard:
        return run_id in _active


def active_count() -> int:
    with _guard:
        return len(_active)


def cancel_run(run_id: str) -> bool:
    with _guard:
        ctl = _active.get(run_id)
        if not ctl:
            return False
        ctl.cancel()
        return True


def was_cancelled(run_id: str) -> bool:
    with _guard:
        ctl = _active.get(run_id)
        if ctl:
            return ctl.cancelled
    with get_connection() as conn:
        row = conn.execute("SELECT cancelled FROM run_execution_state WHERE run_id=?", (run_id,)).fetchone()
    return bool(row and row[0])


def activity_result_detail(status: str, result: ProviderCallResult, *, local: bool) -> str:
    if status == "timeout":
        return "Request exceeded the configured time limit."
    if status == "cancelled":
        return "Request cancelled; provider may still be stopping."
    if local and result.error:
        # Only allow fixed local-adapter diagnostic patterns, not arbitrary model text,
        # provider response bodies, credentials, prompts, or hosted SDK errors.
        detail = result.error.removeprefix("provider_error: ")
        if detail.startswith("HTTP ") and ": local runtime " in detail:
            code, _, reason = detail.partition(": ")
            if code[5:].isdigit() and reason in {
                "local runtime reported insufficient memory; try a smaller model or reduce concurrent calls",
                "local runtime could not find the model or chat endpoint; refresh models and test its connection",
                "local runtime is busy or unavailable; retry or reduce concurrent calls",
                "local runtime reported a model runner stopped; check its logs and available memory",
                "local runtime reports this model cannot generate chat replies; refresh models",
                "local runtime rejected or failed the request; inspect runtime logs",
            }:
                return detail
        if detail in {
            "local runtime connection or response timed out",
            "local runtime connection failed; check the server is running",
            "local runtime communication interrupted; check runtime logs",
            "local runtime exceeded its request deadline",
            "local runtime returned an invalid response; check runtime logs",
            "local model returned no final answer",
        }:
            return detail
    return "Model call failed; see the reply details."


async def bounded_call(ctl: RunControl, adapter, prompt: str, role, semaphore, timeout_seconds: float, *, phase="answer", round_index=0):
    """Return (status,result), always recording observed lifecycle; no prompt or answer in telemetry."""
    pid, model = adapter.provider_id, getattr(adapter, "model", None)
    async with semaphore:
        if ctl.cancelled:
            result = ProviderCallResult(error="request_cancelled: stopped before dispatch")
            record_activity(ctl.run_id, "cancelled", pid, model, detail="Stopped before dispatch", phase=phase, round_index=round_index)
            return "cancelled", result
        record_activity(ctl.run_id, "running", pid, model, detail="Request sent to model runtime; runtime scheduling may affect execution", phase=phase, round_index=round_index)
        started = time.perf_counter()
        task = asyncio.create_task(adapter.send_prompt(prompt, role))
        with _guard:
            ctl.tasks.add(task)
            if ctl.cancelled:
                task.cancel()
        try:
            result = await asyncio.wait_for(task, timeout=timeout_seconds)
            status = "error" if result.error else "success"
        except asyncio.TimeoutError:
            status = "timeout"
            result = ProviderCallResult(error="request_timeout: model exceeded the configured deadline", latency_ms=max(1,int((time.perf_counter()-started)*1000)))
        except asyncio.CancelledError:
            if not ctl.cancelled:
                raise
            status = "cancelled"
            result = ProviderCallResult(error="request_cancelled: stopped waiting for model", latency_ms=max(1,int((time.perf_counter()-started)*1000)))
        except Exception:
            status = "error"
            result = ProviderCallResult(error="provider_error: adapter call failed", latency_ms=max(1,int((time.perf_counter()-started)*1000)))
        finally:
            with _guard:
                ctl.tasks.discard(task)
        if ctl.cancelled and status == "success":
            status = "cancelled"
            result = ProviderCallResult(error="request_cancelled: late result discarded", latency_ms=result.latency_ms)
        return status, result
