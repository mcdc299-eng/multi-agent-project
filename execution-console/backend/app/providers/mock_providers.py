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


def extract_conversation_context(prompt: str) -> str:
    """Text between fanout markers; empty if this is a single-turn prompt."""
    start = "Conversation so far:\n"
    end = "\n\nCurrent user message:\n"
    if start in prompt and end in prompt:
        i = prompt.index(start) + len(start)
        j = prompt.index(end, i)
        return prompt[i:j].strip()
    return ""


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


_LAPTOP_LEXICON = (
    "laptop",
    "laptops",
    "macbook",
    "thinkpad",
    "xps",
    "ultrabook",
    "chromebook",
    "notebook",
    "surface laptop",
    "framework laptop",
    "latitude",
    "macos",
    "mac os",
)

_NON_LAPTOP_PRODUCTS = (
    "phone",
    "phones",
    "tablet",
    "camera",
    "headphones",
    "earbuds",
    "gpu",
    "graphics card",
    "monitor",
    "watch",
    "drone",
)

_FOLLOW_UP_CHOOSE_PHRASES = (
    "which should i pick",
    "which one",
    "which of those",
    "which would you",
    "what should i pick",
    "pick one",
    "choose between",
    "better for",
    "your recommendation",
    "what do you recommend",
)

_REFINE_LAPTOP_FOLLOW_UP = (
    "code",
    "coding",
    "developer",
    "travel",
    "portable",
    "portability",
    "battery",
    "keyboard",
    "trackpad",
    " ram",
    "gb ram",
    "memory",
    "gaming",
    "game",
    "gpu",
    "weight",
    "carry",
    "flight",
    "commute",
)

_META_LEXICON = (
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


def _text_has_laptop(text: str) -> bool:
    t = text.lower()
    return any(x in t for x in _LAPTOP_LEXICON)


def _text_has_non_laptop_product(text: str) -> bool:
    t = text.lower()
    return any(x in t for x in _NON_LAPTOP_PRODUCTS)


def _has_shopping_signals(text: str) -> bool:
    t = text.lower()
    has_currency = bool(re.search(r"[\$£€]", t)) or "usd" in t or "gbp" in t or "eur" in t
    has_price_phrase = any(
        x in t for x in ("under ", "below ", "less than ", "budget", "price", "costs ", " dollars", " bucks")
    )
    return bool(
        (has_currency and has_price_phrase)
        or ("best " in t and (has_currency or "under" in t))
        or (has_price_phrase and "buy" in t)
    )


def _follow_up_keeps_laptop_topic(current: str, ctx: str) -> bool:
    """Prior turn was laptop shopping; short follow-up still about that thread."""
    cur = current.lower()
    ctx_l = ctx.lower()
    if not _text_has_laptop(ctx_l) and not _text_has_laptop(cur):
        return False
    if _text_has_laptop(cur):
        return True
    if any(p in cur for p in _FOLLOW_UP_CHOOSE_PHRASES):
        return True
    if any(p in cur for p in _REFINE_LAPTOP_FOLLOW_UP):
        return True
    return False


def infer_conversation_topic(prompt: str) -> str:
    """
    Deterministic keyword topic for mocks and synthesis.
    Uses current user message plus optional 'Conversation so far' block.
    """
    current_raw = extract_current_user_message(prompt)
    current = extract_user_question(current_raw).lower()
    ctx = extract_conversation_context(prompt).lower()
    combined = f"{ctx} {current}".strip()

    if any(x in current for x in _META_LEXICON):
        return "software_meta"

    if _text_has_laptop(combined) or _follow_up_keeps_laptop_topic(current, ctx):
        return "shopping_laptops"

    p = current
    has_currency = bool(re.search(r"[\$£€]", p)) or "usd" in p or "gbp" in p or "eur" in p
    has_price_phrase = any(
        x in p for x in ("under ", "below ", "less than ", "budget", "price", "costs ", " dollars", " bucks")
    )
    product = _text_has_non_laptop_product(combined) or any(
        x in p for x in ("tablet", "phone", "camera", "headphones", "monitor")
    )
    if product or (has_currency and has_price_phrase) or ("best " in p and (has_currency or "under" in p)):
        return "shopping"
    if _has_shopping_signals(combined):
        return "shopping"
    return "general"


def classify_mock_prompt(prompt: str) -> str:
    """Deterministic topic bucket for mock replies and synthesis (no ML, no network)."""
    return infer_conversation_topic(prompt)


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


class MockChatgptProvider(MockProviderBase):
    """Deterministic local stand-in: structured, balanced framing (not the live OpenAI service)."""

    @property
    def provider_id(self) -> str:
        return "mock_chatgpt"

    @property
    def display_name(self) -> str:
        return "Mock ChatGPT"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        _ = role, fingerprint
        bucket = classify_mock_prompt(prompt)
        clip = _clip_prompt(extract_user_question(extract_current_user_message(prompt)), 200)
        combined = (
            extract_conversation_context(prompt) + " " + extract_user_question(extract_current_user_message(prompt))
        ).lower()
        coding = "code" in combined or "coding" in combined or "developer" in combined
        travel = "travel" in combined or "portable" in combined or "flight" in combined or "commute" in combined
        if bucket == "shopping_laptops":
            focus_lines: list[str] = []
            if coding and travel:
                focus_lines.append(
                    "- You called out **coding** and **travel**: prioritize **lightweight** machines, **battery life**, and a **comfortable keyboard/trackpad** over maximum GPU unless you need it."
                )
            elif coding:
                focus_lines.append(
                    "- For **coding**, lean toward **16GB RAM** minimum (32GB if you run VMs or very heavy IDEs), a sharp display, and reliable thermals under sustained compile loads."
                )
            elif travel:
                focus_lines.append(
                    "- For **travel**, weight, **battery**, durability, and a usable keyboard in tight spaces matter more than peak benchmark scores."
                )
            else:
                focus_lines.append(
                    "- Narrow by **use case** (dev, office, creative, light gaming) before comparing model families."
                )
            return "\n".join(
                [
                    "## Mock ChatGPT",
                    f"- **Reflecting your question**: {clip}",
                    "",
                    "### Laptop shopping (context-aware)",
                    *focus_lines,
                    "- **Portability vs performance**: thin **14-inch class** machines travel well; large gaming laptops trade battery and bag-friendliness for GPU headroom.",
                    "- **OS ecosystem** (Windows, macOS, Linux) affects toolchain fit as much as raw specs.",
                    "- **RAM and storage**: **16GB** is a practical floor for serious dev; **32GB** helps with VMs and multitasking.",
                    "- **Verify current listings**: **prices, SKUs, and availability change often**—nothing here is a live quote; check retailers before you buy.",
                ]
            )
        if bucket == "shopping":
            return "\n".join(
                [
                    "## Mock ChatGPT",
                    f"- **Reflecting your question**: {clip}",
                    "",
                    "### Clear framework",
                    "- Start from **how you will use it day to day** (mobility, screen work, creative workloads, gaming, battery life).",
                    "- **Prices, sales, and model availability change quickly**; treat specific SKUs as examples until you verify current listings.",
                    "",
                    "### Decision steps",
                    "- Name **two priorities** you will not compromise on, then compare candidates against them.",
                    "- **Performance vs portability** trades battery, weight, and fan noise against GPU/CPU headroom.",
                ]
            )
        if bucket == "software_meta":
            return "\n".join(
                [
                    "## Mock ChatGPT",
                    f"- **Reflecting your question**: {clip}",
                    "",
                    "### Structured approach",
                    "- Treat this as an **integration-style workflow**: define inputs, run each stage deliberately, inspect artifacts before calling it done.",
                    "",
                    "### What to watch",
                    "- Environment drift (dependencies, ports, database path) is the usual surprise in local runs.",
                ]
            )
        return "\n".join(
            [
                "## Mock ChatGPT",
                f"- **Reflecting your question**: {clip}",
                "",
                "### Answer outline",
                "- Restate the goal in one sentence, then list **2–4 plausible approaches** with the main trade-off for each.",
                "- State what “good enough” looks like given typical time and quality pressure.",
                "",
                "### Next step",
                "- Add **constraints** (time, budget, risk tolerance) so the room can narrow recommendations.",
            ]
        )


class MockClaudeProvider(MockProviderBase):
    """Deterministic local stand-in: careful caveats and missing context (not the live Anthropic service)."""

    @property
    def provider_id(self) -> str:
        return "mock_claude"

    @property
    def display_name(self) -> str:
        return "Mock Claude"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        _ = role, fingerprint
        bucket = classify_mock_prompt(prompt)
        clip = _clip_prompt(extract_user_question(extract_current_user_message(prompt)), 200)
        combined = (
            extract_conversation_context(prompt) + " " + extract_user_question(extract_current_user_message(prompt))
        ).lower()
        coding = "code" in combined or "coding" in combined
        travel = "travel" in combined or "portable" in combined
        if bucket == "shopping_laptops":
            extras: list[str] = []
            if coding:
                extras.append(
                    "- **Local development workload**: Docker/VMs, big builds, or multi-repo tooling raise the **RAM** and **CPU sustained performance** bar."
                )
            if travel:
                extras.append(
                    "- **Travel reality**: screen size vs **weight**, **battery** under real workloads (not just video playback), and charger size."
                )
            return "\n".join(
                [
                    "## Mock Claude",
                    f"- **Your question**: {clip}",
                    "",
                    "### Open questions (laptop pick)",
                    "- **OS preference** (macOS vs Windows vs Linux) and any must-have apps.",
                    "- **Screen size** (compact 13–14in vs roomier 15–16in) and matte vs glossy in bright rooms.",
                    "- **GPU**: do you need discrete graphics for gaming, 3D, or ML—or is integrated graphics enough?",
                    "- **RAM floor**: **16GB** minimum for many dev setups; **32GB** if you run VMs or huge projects.",
                    "- **Keyboard/trackpad** quality and **warranty/support** where you live.",
                    *extras,
                    "",
                    "### Caveats",
                    "- **Stale pricing and listings**—confirm **current** retailer pages; this mock does not browse the web.",
                    "- **Gaming laptops** can be loud/heavy; great if you need GPU power, awkward default for **travel + coding** unless you truly need the GPU.",
                ]
            )
        if bucket == "shopping":
            return "\n".join(
                [
                    "## Mock Claude",
                    f"- **Your question**: {clip}",
                    "",
                    "### What we’d want to pin down",
                    "- **Operating system** needs (or lock-in to a specific ecosystem).",
                    "- **Primary use case** intensity: browsing/office vs software dev vs gaming vs video/3D.",
                    "- **Portability**: weight limits, bag size, need for all-day battery away from outlets.",
                    "- **Display**: size, resolution, matte vs glossy, color accuracy needs.",
                    "- **Performance floor**: integrated vs discrete GPU, RAM and storage minimums, upgradeability.",
                    "- **Support**: warranty length, accidental damage, regional service quality.",
                    "",
                    "### Caveats",
                    "- **Stale pricing**: nothing here reflects current deals, tax, or shipping—check retailers before you buy.",
                    "- **Spec sheet traps**: peak wattage vs sustained performance, keyboard feel, and thermals matter in real use.",
                ]
            )
        if bucket == "software_meta":
            return "\n".join(
                [
                    "## Mock Claude",
                    f"- **Your question**: {clip}",
                    "",
                    "### Caveats",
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
                "## Mock Claude",
                f"- **Your question**: {clip}",
                "",
                "### Assumptions to verify",
                "- **Success criteria** and how you will measure them.",
                "- **Who needs to agree** before you commit (team, client, compliance).",
                "- **Timeline and budget**, including opportunity cost of delay.",
                "",
                "### What could go wrong",
                "- Over-fitting a plan to today’s constraints while ignoring **reversibility** and **exit options**.",
                "- Confusing activity (busywork) with progress toward the stated outcome.",
            ]
        )


class MockGeminiProvider(MockProviderBase):
    """Deterministic local stand-in: alternatives and comparisons (not the live Google service)."""

    @property
    def provider_id(self) -> str:
        return "mock_gemini"

    @property
    def display_name(self) -> str:
        return "Mock Gemini"

    def _format_output(self, prompt: str, role: ProviderRole, fingerprint: str) -> str:
        _ = role, fingerprint
        bucket = classify_mock_prompt(prompt)
        clip = _clip_prompt(extract_user_question(extract_current_user_message(prompt)), 200)
        combined = (
            extract_conversation_context(prompt) + " " + extract_user_question(extract_current_user_message(prompt))
        ).lower()
        coding_travel = ("code" in combined or "coding" in combined) and (
            "travel" in combined or "portable" in combined
        )
        if bucket == "shopping_laptops":
            if coding_travel:
                rec_body = "\n".join(
                    [
                        "### Recommendation (laptop, coding + travel)",
                        "- Favor a **lightweight ~14-inch productivity** laptop with **strong battery** and a **good keyboard**, not a heavy gaming chassis unless you truly need a discrete **GPU**.",
                        "- Target **16GB RAM** minimum; choose **32GB** if you run VMs, big builds, or many containers.",
                        "- **macOS**: look at **MacBook Air / Pro** class machines that match your performance needs.",
                        "- **Windows / Linux**: consider **ThinkPad** / **ThinkPad X1** class, **Dell XPS**, **Latitude**, or **Framework** families—compare **current** configs and reviews.",
                        "- **Avoid** thick **gaming** laptops for carry-heavy travel unless GPU workloads justify the weight and shorter unplugged time.",
                        "- **Verify** specs and **pricing** on retailer sites today; listings change.",
                    ]
                )
            else:
                rec_body = "\n".join(
                    [
                        "### Recommendation (laptop)",
                        "- Lock **OS** and **form factor** first, then shortlist **3–5 current SKUs** with the right **RAM**, **storage**, and **GPU** tier for your workload.",
                        "- Prefer reviews that cover **thermals**, **keyboard**, **battery** under real work, not just benchmarks.",
                        "- **Double-check** **prices** and availability before buying—no live web lookup here.",
                    ]
                )
            return "\n".join(
                [
                    "## Mock Gemini",
                    f"- **Your question**: {clip}",
                    "",
                    rec_body,
                    "",
                    "**Follow-up**: Do you prefer **macOS**, **Windows**, or **Linux** for your dev workflow?",
                ]
            )
        if bucket == "shopping":
            return "\n".join(
                [
                    "## Mock Gemini",
                    f"- **Your question**: {clip}",
                    "",
                    "### Compare options",
                    "- **Path A — maximum portability**: smaller screen, longer battery, lighter charger; may cap GPU and thermals.",
                    "- **Path B — maximum workspace**: larger screen and often better cooling; heavier in the bag.",
                    "- **Path C — GPU-forward**: better for gaming or GPU workloads; usually louder and less travel-friendly.",
                    "",
                    "### Trade-offs to weigh",
                    "- Pick **two non‑negotiables** (battery, weight, GPU, display, silence), then shortlist against those—not against every spec.",
                    "",
                    "### Note on prices",
                    "- **Double-check** retailers; this mock does not browse the web or quote live prices.",
                    "",
                    "**Follow-up**: What is your primary use (gaming, coding, office, school, travel) and do you need Windows, macOS, or either?",
                ]
            )
        if bucket == "software_meta":
            return "\n".join(
                [
                    "## Mock Gemini",
                    f"- **Your question**: {clip}",
                    "",
                    "### Practical paths",
                    "- **Fast validation**: run the smallest slice end-to-end on a clean environment and log each step.",
                    "- **Broader confidence**: repeat with a second environment or dataset before treating results as general.",
                    "",
                    "### If something fails",
                    "- Narrow it to **data**, **configuration**, or **network** before changing code and architecture at once.",
                ]
            )
        return "\n".join(
            [
                "## Mock Gemini",
                f"- **Your question**: {clip}",
                "",
                "### Alternative angles",
                "- Lay out **2–4 credible approaches** and what you gain or lose with each (speed, cost, risk, simplicity).",
                "",
                "### Tie-breaker",
                "- Choose the path that still works if your **riskiest assumption** is wrong.",
                "",
                "**Follow-up**: What would you optimize for first—**speed**, **cost**, or **safety margin**?",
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
