from typing import Protocol


class ProviderAdapter(Protocol):
    """Provider contract for future external/local model adapters."""

    name: str

    def generate(self, prompt: str) -> str:
        """Generate a provider response from a prompt."""
        ...
