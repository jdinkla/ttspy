"""TTS providers registry."""

from typing import Literal

from .base import BaseTTSProvider
from .elevenlabs import ElevenLabsProvider
from .google import GoogleTTSProvider
from .openai import OpenAIProvider

ProviderName = Literal["elevenlabs", "google", "openai"]

_PROVIDERS: dict[str, type[BaseTTSProvider]] = {
    "elevenlabs": ElevenLabsProvider,
    "google": GoogleTTSProvider,
    "openai": OpenAIProvider,
}


def get_provider(name: str, api_key: str | None = None) -> BaseTTSProvider:
    """Get a provider instance by name.

    Args:
        name: Provider name (elevenlabs, google, openai).
        api_key: Optional API key to pass to the provider.

    Returns:
        Provider instance.

    Raises:
        ValueError: If provider name is not recognized.
    """
    if name not in _PROVIDERS:
        raise ValueError(
            f"Unknown provider '{name}'. "
            f"Available providers: {list(_PROVIDERS.keys())}"
        )

    provider_class = _PROVIDERS[name]
    return provider_class(api_key=api_key)


def list_providers() -> list[str]:
    """List available provider names."""
    return list(_PROVIDERS.keys())


__all__ = [
    "BaseTTSProvider",
    "ElevenLabsProvider",
    "GoogleTTSProvider",
    "OpenAIProvider",
    "ProviderName",
    "get_provider",
    "list_providers",
]
