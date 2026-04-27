from typing import Protocol

from app.models import ProviderCallResult, ProviderCapability, ProviderRole, ProviderType


class ProviderAdapter(Protocol):
    """Contract for mock and future local provider adapters (no external SDKs)."""

    provider_id: str
    display_name: str
    provider_type: ProviderType
    model: str
    capabilities: ProviderCapability

    async def send_prompt(self, prompt: str, role: ProviderRole) -> ProviderCallResult:
        """Return a structured provider result; set error for soft failures."""
        ...
