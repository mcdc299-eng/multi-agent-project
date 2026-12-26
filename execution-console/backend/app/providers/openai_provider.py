from __future__ import annotations

import asyncio
import time
from typing import Any

import openai

from app.config import get_settings
from app.models import ProviderCallResult, ProviderCapability, ProviderRole
from app.services.provider_prompting import build_provider_instructions


class OpenAIResponsesProvider:
    """OpenAI Responses API adapter (official SDK); opt-in via ENABLE_REAL_PROVIDERS and API key."""

    provider_id: str = "openai_responses"
    display_name: str = "OpenAI (Responses API)"

    @property
    def model(self) -> str:
        return get_settings().openai_model

    @property
    def capabilities(self) -> ProviderCapability:
        s = get_settings()
        key_ok = bool(s.openai_api_key)
        enabled = bool(s.enable_real_providers and key_ok)
        if not s.enable_real_providers:
            reason = "ENABLE_REAL_PROVIDERS is false; enable locally to allow outbound OpenAI calls."
        elif not key_ok:
            reason = "OPENAI_API_KEY is not set."
        else:
            reason = None
        return ProviderCapability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            provider_type="chat_reasoning",
            supports_streaming=False,
            supports_files=False,
            supports_web=False,
            supports_code_execution=False,
            requires_external_network=True,
            cost_category="medium",
            configured=key_ok,
            enabled=enabled,
            disabled_reason=reason if not enabled else None,
        )

    async def send_prompt(self, prompt: str, role: ProviderRole) -> ProviderCallResult:
        cap = self.capabilities
        if not cap.enabled:
            return ProviderCallResult(
                output=None,
                error=cap.disabled_reason or "OpenAI provider is disabled.",
                latency_ms=0,
            )

        s = get_settings()
        instructions = build_provider_instructions(role)
        start = time.perf_counter()
        try:
            client = openai.OpenAI(api_key=s.openai_api_key, max_retries=0, timeout=180)
            response = await asyncio.to_thread(client.responses.create,
                model=s.openai_model,
                instructions=instructions,
                input=prompt,
            )
            text = self._extract_output_text(response)
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            if not text:
                return ProviderCallResult(
                    output=None,
                    error="openai_error: empty response text",
                    latency_ms=max(1, elapsed_ms),
                )
            usage = getattr(response, "usage", None)
            return ProviderCallResult(output=text, error=None, latency_ms=max(1, elapsed_ms),
                input_tokens=getattr(usage, "input_tokens", None), output_tokens=getattr(usage, "output_tokens", None))
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return ProviderCallResult(
                output=None,
                error=f"openai_error: {exc}",
                latency_ms=max(1, elapsed_ms),
            )

    def _extract_output_text(self, response: Any) -> str:
        text = getattr(response, "output_text", None)
        if isinstance(text, str) and text.strip():
            return text.strip()
        # Fallback: walk output items if present
        out = getattr(response, "output", None) or []
        parts: list[str] = []
        for item in out:
            if getattr(item, "type", None) == "message":
                content = getattr(item, "content", None) or []
                for block in content:
                    if getattr(block, "type", None) in ("output_text", "text"):
                        t = getattr(block, "text", None)
                        if isinstance(t, str):
                            parts.append(t)
            elif getattr(item, "type", None) == "output_text":
                t = getattr(item, "text", None)
                if isinstance(t, str):
                    parts.append(t)
        return "\n".join(parts).strip()
