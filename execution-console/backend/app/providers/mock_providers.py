from __future__ import annotations

import hashlib
import time
from abc import ABC, abstractmethod

from app.models import ProviderCallResult, ProviderCapability, ProviderRole, ProviderType


def _prompt_fingerprint(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]


class MockProviderBase(ABC):
    """Deterministic mock provider: no network, stable output for tests and synthesis."""

    model: str = "mock-deterministic-v1"

    def __init__(self) -> None:
        self.capabilities = ProviderCapability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            provider_type="mock",
            supports_streaming=False,
            supports_files=False,
            supports_web=False,
            supports_code_execution=False,
            requires_external_network=False,
            cost_category="free_local",
            configured=True,
            enabled=True,
            disabled_reason=None,
        )

    @property
    @abstractmethod
    def provider_id(self) -> str: ...

    @property
    @abstractmethod
    def display_name(self) -> str: ...

    @property
    def provider_type(self) -> ProviderType:
        return "mock"

    async def send_prompt(self, prompt: str, role: ProviderRole) -> ProviderCallResult:
        start = time.perf_counter()
        fp = _prompt_fingerprint(prompt)
        body = self._format_output(prompt, role, fp)
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return ProviderCallResult(output=body, error=None, latency_ms=max(1, elapsed_ms))

    @abstractmethod
    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str: ...


class MockArchitectProvider(MockProviderBase):
    @property
    def provider_id(self) -> str:
        return "mock_architect"

    @property
    def display_name(self) -> str:
        return "Mock Architect"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        return "\n".join(
            [
                "## Architecture perspective (mock)",
                f"- **Role**: {role}",
                f"- **Input fingerprint**: `{fingerprint}`",
                "",
                "### Components",
                "1. Clear boundary between prompt handling and execution persistence.",
                "2. Provider abstraction with a single `send_prompt` entry point.",
                "3. Run-scoped storage for provider outputs and synthesis artifacts.",
                "",
                "### Design notes",
                "- Prefer explicit state transitions (reframe → fanout → synthesize) over implicit side effects.",
                "- Keep exports as a read model over persisted rows.",
                "",
                "### Open design choices",
                "- How many provider roles to surface in the UI vs. API-only.",
            ]
        )


class MockCriticProvider(MockProviderBase):
    @property
    def provider_id(self) -> str:
        return "mock_critic"

    @property
    def display_name(self) -> str:
        return "Mock Critic"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        return "\n".join(
            [
                "## Critique / risk review (mock)",
                f"- **Role**: {role}",
                f"- **Input fingerprint**: `{fingerprint}`",
                "",
                "### Failure modes",
                "- Partial fanout: operator may act on a subset of provider outputs.",
                "- Stale prompt: if reframe is skipped, downstream reasoning keys off raw ask only.",
                "",
                "### Gaps",
                "- No live tool execution in mock mode; verification steps are descriptive only.",
                "- Synthesis is template-driven; not a substitute for human review.",
                "",
                "### Residual risk",
                "Medium (mock): outputs are deterministic and may miss domain-specific hazards.",
            ]
        )


class MockImplementerProvider(MockProviderBase):
    @property
    def provider_id(self) -> str:
        return "mock_implementer"

    @property
    def display_name(self) -> str:
        return "Mock Implementer"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        return "\n".join(
            [
                "## Implementation plan (mock)",
                f"- **Role**: {role}",
                f"- **Input fingerprint**: `{fingerprint}`",
                "",
                "### Steps",
                "1. Add persistence table for provider runs keyed by `run_id`.",
                "2. Implement fanout orchestration with per-provider error capture.",
                "3. Add synthesis service that reads successful runs and emits `synthesis_summary`.",
                "",
                "### Verification",
                "- Run backend tests with isolated `EXECUTION_CONSOLE_DB_PATH`.",
                "- Run verifier: health → providers → run → reframe → fanout → synthesize → export.",
                "",
                "### Rollback",
                "- Fanout and synthesis are additive; disable UI controls if backend unavailable.",
            ]
        )


class MockFaultyProvider(MockProviderBase):
    """Always fails; used to prove fanout continues when one provider errors."""

    @property
    def provider_id(self) -> str:
        return "mock_faulty"

    @property
    def display_name(self) -> str:
        return "Mock Faulty (error path test)"

    async def send_prompt(self, prompt: str, role: ProviderRole) -> ProviderCallResult:
        _ = (prompt, role)
        return ProviderCallResult(
            output=None,
            error="deterministic_mock_provider_failure: mock_faulty always errors",
            latency_ms=1,
        )

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        _ = (prompt, role, fingerprint)
        return ""
