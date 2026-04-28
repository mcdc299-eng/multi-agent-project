from __future__ import annotations

from app.models import ProviderCapability
from app.providers.anthropic_provider import AnthropicMessagesProvider
from app.providers.base import ProviderAdapter
from app.providers.mock_providers import (
    MockArchitectProvider,
    MockCriticProvider,
    MockFaultyProvider,
    MockGeneralistProvider,
    MockImplementerProvider,
    MockRecommenderProvider,
    MockScaffoldCriticProvider,
)
from app.providers.openai_provider import OpenAIResponsesProvider

_MOCK_ORDER = (
    "mock_generalist",
    "mock_critic",
    "mock_recommender",
    "mock_architect",
    "mock_dev_critic",
    "mock_implementer",
    "mock_faulty",
)

_ADAPTERS: dict[str, ProviderAdapter] = {
    "mock_generalist": MockGeneralistProvider(),
    "mock_critic": MockCriticProvider(),
    "mock_recommender": MockRecommenderProvider(),
    "mock_architect": MockArchitectProvider(),
    "mock_dev_critic": MockScaffoldCriticProvider(),
    "mock_implementer": MockImplementerProvider(),
    "mock_faulty": MockFaultyProvider(),
    "openai_responses": OpenAIResponsesProvider(),
    "anthropic_messages": AnthropicMessagesProvider(),
}


def list_provider_capabilities() -> list[ProviderCapability]:
    caps: list[ProviderCapability] = []
    for key in _MOCK_ORDER:
        caps.append(_ADAPTERS[key].capabilities)
    for key in ("openai_responses", "anthropic_messages"):
        caps.append(_ADAPTERS[key].capabilities)
    return caps


def get_available_provider_ids() -> list[str]:
    return sorted(_ADAPTERS.keys())


def get_provider(provider_id: str) -> ProviderAdapter:
    adapter = _ADAPTERS.get(provider_id)
    if adapter is None:
        raise KeyError(provider_id)
    return adapter
