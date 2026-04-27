from __future__ import annotations

from app.models import ProviderCapability
from app.providers.base import ProviderAdapter
from app.providers.mock_providers import (
    MockArchitectProvider,
    MockCriticProvider,
    MockFaultyProvider,
    MockImplementerProvider,
)

_ADAPTERS: dict[str, ProviderAdapter] = {
    "mock_architect": MockArchitectProvider(),
    "mock_critic": MockCriticProvider(),
    "mock_implementer": MockImplementerProvider(),
    "mock_faulty": MockFaultyProvider(),
}


def list_provider_capabilities() -> list[ProviderCapability]:
    return [adapter.capabilities for adapter in _ADAPTERS.values()]


def get_available_provider_ids() -> list[str]:
    return sorted(_ADAPTERS.keys())


def get_provider(provider_id: str) -> ProviderAdapter:
    adapter = _ADAPTERS.get(provider_id)
    if adapter is None:
        raise KeyError(provider_id)
    return adapter
