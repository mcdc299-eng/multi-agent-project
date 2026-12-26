from __future__ import annotations

from app.models import ProviderCapability
from app.providers.anthropic_provider import AnthropicMessagesProvider
from app.providers.base import ProviderAdapter
from app.providers.mock_providers import (
    MockArchitectProvider,
    MockChatgptProvider,
    MockClaudeProvider,
    MockFaultyProvider,
    MockGeminiProvider,
    MockImplementerProvider,
    MockScaffoldCriticProvider,
)
from app.providers.openai_provider import OpenAIResponsesProvider
from app.providers.local_provider import list_local_adapters

"""Map legacy mock IDs to canonical room mocks (same adapter behavior)."""
LEGACY_MOCK_PROVIDER_ALIASES: dict[str, str] = {
    "mock_generalist": "mock_chatgpt",
    "mock_critic": "mock_claude",
    "mock_recommender": "mock_gemini",
}

_MOCK_ORDER = (
    "mock_chatgpt",
    "mock_claude",
    "mock_gemini",
    "mock_architect",
    "mock_dev_critic",
    "mock_implementer",
    "mock_faulty",
)

_ADAPTERS: dict[str, ProviderAdapter] = {
    "mock_chatgpt": MockChatgptProvider(),
    "mock_claude": MockClaudeProvider(),
    "mock_gemini": MockGeminiProvider(),
    "mock_architect": MockArchitectProvider(),
    "mock_dev_critic": MockScaffoldCriticProvider(),
    "mock_implementer": MockImplementerProvider(),
    "mock_faulty": MockFaultyProvider(),
    "openai_responses": OpenAIResponsesProvider(),
    "anthropic_messages": AnthropicMessagesProvider(),
}


def resolve_provider_id(provider_id: str) -> str:
    """Canonical provider id for fanout, storage, and policy (legacy aliases supported)."""
    return LEGACY_MOCK_PROVIDER_ALIASES.get(provider_id, provider_id)


def list_provider_capabilities() -> list[ProviderCapability]:
    caps: list[ProviderCapability] = [adapter.capabilities for adapter in list_local_adapters()]
    for key in _MOCK_ORDER:
        caps.append(_ADAPTERS[key].capabilities)
    for key in ("openai_responses", "anthropic_messages"):
        caps.append(_ADAPTERS[key].capabilities)
    return caps


def get_available_provider_ids() -> list[str]:
    return sorted([*list(_ADAPTERS.keys()), *(adapter.provider_id for adapter in list_local_adapters())])


def get_provider(provider_id: str) -> ProviderAdapter:
    canonical = resolve_provider_id(provider_id)
    adapter = _ADAPTERS.get(canonical)
    if adapter is None and canonical.startswith("local_"):
        adapter = next((a for a in list_local_adapters() if a.provider_id == canonical), None)
    if adapter is None:
        raise KeyError(provider_id)
    return adapter
