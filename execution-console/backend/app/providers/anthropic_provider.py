from __future__ import annotations

import asyncio
import time
from typing import Any

import anthropic

from app.config import get_settings
from app.models import ProviderCallResult, ProviderCapability, ProviderRole
from app.services.provider_prompting import build_provider_instructions


class AnthropicMessagesProvider:
    """Anthropic Messages API adapter (official SDK); opt-in via ENABLE_REAL_PROVIDERS and API key."""

    provider_id: str = "anthropic_messages"
    display_name: str = "Anthropic Claude (Messages API)"

    @property
    def model(self) -> str:
        return get_settings().anthropic_model

    @property
    def capabilities(self) -> ProviderCapability:
        s = get_settings()
        key_ok = bool(s.anthropic_api_key)
        enabled = bool(s.enable_real_providers and key_ok)
        if not s.enable_real_providers:
            reason = "ENABLE_REAL_PROVIDERS is false; enable locally to allow outbound Anthropic calls."
        elif not key_ok:
            reason = "ANTHROPIC_API_KEY is not set."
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
                error=cap.disabled_reason or "Anthropic provider is disabled.",
                latency_ms=0,
            )

        s = get_settings()
        system = build_provider_instructions(role)
        start = time.perf_counter()
        try:
            client = anthropic.Anthropic(api_key=s.anthropic_api_key, max_retries=0, timeout=180)
            message = await asyncio.to_thread(client.messages.create,
                model=s.anthropic_model,
                max_tokens=1200,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            )
            text = self._extract_text(message)
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            if not text:
                return ProviderCallResult(
                    output=None,
                    error="anthropic_error: empty response text",
                    latency_ms=max(1, elapsed_ms),
                )
            usage = getattr(message, "usage", None)
            return ProviderCallResult(output=text, error=None, latency_ms=max(1, elapsed_ms),
                input_tokens=getattr(usage, "input_tokens", None), output_tokens=getattr(usage, "output_tokens", None))
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return ProviderCallResult(
                output=None,
                error=f"anthropic_error: {exc}",
                latency_ms=max(1, elapsed_ms),
            )

    def _extract_text(self, message: Any) -> str:
        parts: list[str] = []
        for block in getattr(message, "content", None) or []:
            btype = getattr(block, "type", None)
            if btype == "text":
                t = getattr(block, "text", None)
                if isinstance(t, str):
                    parts.append(t)
        return "\n".join(parts).strip()
