from __future__ import annotations

import hashlib
import re
import time
from abc import ABC, abstractmethod

from app.models import ProviderCallResult, ProviderCapability, ProviderRole, ProviderType


def _prompt_fingerprint(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]


def extract_current_user_message(prompt: str) -> str:
    """When fanout sends wrapped context, classify and quote only the latest user line."""
    marker = "\n\nCurrent user message:\n"
    if marker in prompt:
        return prompt.split(marker, 1)[-1].strip()
    return (prompt or "").strip()


def extract_user_question(prompt: str) -> str:
    """
    Strip internal execution-console reframe wrappers so mocks answer the user's real ask.
    If the text looks like a reframed block (Run Type / Raw Ask / Reframe this ask), keep only Raw Ask.
    """
    t = (prompt or "").strip()
    if not t:
        return t
    low = t.lower()
    if "raw ask:" in low:
        idx = low.index("raw ask:")
        after = t[idx + len("raw ask:") :].strip()
        for sep in ("\n\n", "\r\n\r\n", "\nReframe", "\r\nReframe"):
            pos = after.find(sep)
            if pos != -1:
                after = after[:pos].strip()
                break
        return after.strip() or t
    lines_out: list[str] = []
    skip_meta = True
    for ln in t.splitlines():
        s = ln.strip()
        if skip_meta and s.lower().startswith(("run type:", "sensitivity:")):
            continue
        skip_meta = False
        lines_out.append(ln)
    return "\n".join(lines_out).strip() or t


def classify_mock_prompt(prompt: str) -> str:
    """Deterministic topic bucket for mock replies and synthesis (no ML, no network)."""
    p = extract_user_question(extract_current_user_message(prompt)).lower()
    has_currency = bool(re.search(r"[\$£€]", p)) or "usd" in p or "gbp" in p or "eur" in p
    has_price_phrase = any(
        x in p for x in ("under ", "below ", "less than ", "budget", "price", "costs ", " dollars", " bucks")
    )
    product = any(
        x in p
        for x in (
            "laptop",
            "laptops",
            "macbook",
            "chromebook",
            "notebook",
            "ultrabook",
            "phone",
            "tablet",
            "camera",
            "headphones",
            "gpu",
            "monitor",
        )
    )
    if product or (has_currency and has_price_phrase) or ("best " in p and (has_currency or "under" in p)):
        return "shopping"
    if any(
        x in p
        for x in (
            "fanout",
            "synthesis",
            "execution console",
            "provider run",
            "reframe",
            "/runs/",
            "pytest",
            "verify_backend",
            "uvicorn",
            "fastapi",
            "sqlite",
        )
    ):
        return "software_meta"
    return "general"


def _clip_prompt(prompt: str, max_len: int = 200) -> str:
    t = " ".join(prompt.split())
    if len(t) <= max_len:
        return t
    return t[: max_len - 1] + "…"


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


class MockGeneralistProvider(MockProviderBase):
    @property
    def provider_id(self) -> str:
        return "mock_generalist"

    @property
    def display_name(self) -> str:
        return "Generalist"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        _ = role, fingerprint
        bucket = classify_mock_prompt(prompt)
        clip = _clip_prompt(extract_user_question(extract_current_user_message(prompt)), 200)
        if bucket == "shopping":
            return "\n".join(
                [
                    "## Generalist",
                    f"- **Reflecting your question**: {clip}",
                    "",
                    "### How to think about it",
                    "- Start from **how you will use it day to day** (mobility, screen work, creative workloads, gaming, battery life).",
                    "- **Prices, sales, and model availability change quickly**; treat specific SKUs as examples until you verify current listings.",
                    "",
                    "### Practical angles",
                    "- **Performance vs portability** usually trades battery, weight, and fan noise against GPU/CPU headroom.",
                    "- **Ecosystem and OS** (Windows, macOS, Linux) can matter as much as raw specs for apps and workflows.",
                ]
            )
        if bucket == "software_meta":
            return "\n".join(
                [
                    "## Generalist",
                    f"- **Reflecting your question**: {clip}",
                    "",
                    "### Framing",
                    "- You are describing an **integration-style workflow** (multiple steps, persisted outputs, verification).",
                    "- A good mental model is: define inputs, run each stage deliberately, then inspect artifacts before declaring success.",
                    "",
                    "### What to watch",
                    "- Environment drift (dependencies, ports, database path) is the usual surprise in local runs.",
                ]
            )
        return "\n".join(
            [
                "## Generalist",
                f"- **Reflecting your question**: {clip}",
                "",
                "### Summary",
                "- Restate the goal in one sentence, then list **2–4 plausible approaches** with the main trade-off for each.",
                "- Call out **who the decision affects** and what “good enough” looks like on a tight timeline.",
                "",
                "### Next refinement",
                "- Add **constraints** (time, budget, quality bar, risk tolerance) so recommendations can narrow.",
            ]
        )


class MockCriticProvider(MockProviderBase):
    """User-facing critic: constraints, risks, and missing information."""

    @property
    def provider_id(self) -> str:
        return "mock_critic"

    @property
    def display_name(self) -> str:
        return "Critic"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        _ = role, fingerprint
        bucket = classify_mock_prompt(prompt)
        clip = _clip_prompt(extract_user_question(extract_current_user_message(prompt)), 200)
        if bucket == "shopping":
            return "\n".join(
                [
                    "## Critic",
                    f"- **Your question**: {clip}",
                    "",
                    "### Missing constraints",
                    "- **Operating system** needs (or lock-in to a specific ecosystem).",
                    "- **Primary use case** intensity: browsing/office vs software dev vs gaming vs video/3D.",
                    "- **Portability**: weight limits, bag size, need for all-day battery away from outlets.",
                    "- **Display**: size, resolution, matte vs glossy, color accuracy needs.",
                    "- **Performance floor**: integrated vs discrete GPU, RAM and storage minimums, upgradeability.",
                    "- **Support**: warranty length, accidental damage, regional service quality.",
                    "",
                    "### Risks",
                    "- **Stale pricing**: nothing here reflects current deals, tax, or shipping—check retailers before you buy.",
                    "- **Spec sheet traps**: peak wattage vs sustained performance, keyboard feel, and thermals matter in real use.",
                ]
            )
        if bucket == "software_meta":
            return "\n".join(
                [
                    "## Critic",
                    f"- **Your question**: {clip}",
                    "",
                    "### Risks",
                    "- Skipping a step (for example reframing or policy checks) can make later results look valid when they are not.",
                    "- Local-only flows will not catch production-only failures: auth, HTTPS cookies, real provider quotas, and latency.",
                    "",
                    "### Gaps",
                    "- Confirm **which environment** this run targets (developer laptop vs CI vs shared server).",
                    "- Ensure **secrets and keys** are never committed in real projects.",
                ]
            )
        return "\n".join(
            [
                "## Critic",
                f"- **Your question**: {clip}",
                "",
                "### Missing assumptions",
                "- **Success criteria** and how you will measure them.",
                "- **Stakeholders** who can veto or redirect the work.",
                "- **Timeline and budget**, including opportunity cost of delay.",
                "",
                "### Failure modes",
                "- Over-fitting a plan to today’s constraints while ignoring **reversibility** and **exit options**.",
                "- Confusing activity (busywork) with progress toward the stated outcome.",
            ]
        )


class MockRecommenderProvider(MockProviderBase):
    @property
    def provider_id(self) -> str:
        return "mock_recommender"

    @property
    def display_name(self) -> str:
        return "Recommender"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        _ = role, fingerprint
        bucket = classify_mock_prompt(prompt)
        clip = _clip_prompt(extract_user_question(extract_current_user_message(prompt)), 200)
        if bucket == "shopping":
            return "\n".join(
                [
                    "## Recommender",
                    f"- **Your question**: {clip}",
                    "",
                    "### Decision framework",
                    "1. Pick **two priorities** you will not compromise on (examples: battery + quiet operation, or GPU + high refresh display).",
                    "2. Choose **OS and form factor** (13–14in portability vs 15–16in workspace).",
                    "3. Shortlist **3–5 models**, then compare **warranty**, reviews, thermals, keyboard, and trackpad.",
                    "",
                    "### Note on prices",
                    "- Any model names you see elsewhere should be **double-checked** against current retailers; nothing here browses the web.",
                    "",
                    "**Follow-up**: What is your primary use (gaming, coding, office, school, travel) and do you need Windows, macOS, or either?",
                ]
            )
        if bucket == "software_meta":
            return "\n".join(
                [
                    "## Recommender",
                    f"- **Your question**: {clip}",
                    "",
                    "### Recommended next step",
                    "- Run your **end-to-end script** on a clean environment (fresh DB path) and keep logs for each stage.",
                    "- Capture **artifacts** (exports, synthesis summary) and review them before treating the run as done.",
                    "",
                    "### If something fails",
                    "- Isolate whether it is **data**, **configuration**, or **network**; fix the narrowest layer first.",
                ]
            )
        return "\n".join(
            [
                "## Recommender",
                f"- **Your question**: {clip}",
                "",
                "### Recommendation",
                "- Choose the option that **best survives** the critic’s list of gaps while meeting your top two priorities.",
                "",
                "### Next step",
                "- Run a **small experiment** (time-boxed) to validate the riskiest assumption; then revisit scope.",
                "",
                "**Follow-up**: What deadline matters most, and what would you consider a successful outcome?",
            ]
        )


class MockArchitectProvider(MockProviderBase):
    @property
    def provider_id(self) -> str:
        return "mock_architect"

    @property
    def display_name(self) -> str:
        return "Development Architect (scaffold)"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        return "\n".join(
            [
                "## Architecture perspective (development scaffold)",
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


class MockScaffoldCriticProvider(MockProviderBase):
    """Deterministic repo-scaffold critic for development presets and regression tests."""

    @property
    def provider_id(self) -> str:
        return "mock_dev_critic"

    @property
    def display_name(self) -> str:
        return "Development Critic (scaffold)"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        return "\n".join(
            [
                "## Critique / risk review (development scaffold)",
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
        return "Development Implementer (scaffold)"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        return "\n".join(
            [
                "## Implementation plan (development scaffold)",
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
