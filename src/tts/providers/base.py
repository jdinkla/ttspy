"""Base classes for TTS providers."""

import os
from abc import ABC, abstractmethod

from ..models import ProviderCapabilities, TTSResult, VoiceInfo


class BaseTTSProvider(ABC):
    """Abstract base class for TTS providers."""

    def __init__(self, api_key: str | None = None):
        self._api_key = api_key

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name identifier."""
        ...

    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """Provider capabilities and constraints."""
        ...

    @abstractmethod
    def generate_audio(
        self,
        text: str,
        voice_id: str,
        model: str | None = None,
        audio_format: str | None = None,
        prompt: str | None = None,
        previous_text: str | None = None,
        next_text: str | None = None,
        language_code: str | None = None,
    ) -> TTSResult:
        """Generate speech audio from text.

        Args:
            text: Text to convert to speech.
            voice_id: Voice identifier.
            model: Model to use (provider-specific). None = provider default.
            audio_format: Audio format (provider-specific). None = provider default.
            prompt: Emotional/style prompt (Gemini and OpenAI gpt-* models).
            previous_text: Text before this chunk for prosody continuity.
            next_text: Text after this chunk for prosody continuity.
            language_code: BCP-47 language code. None = provider default.

        Returns:
            TTSResult with audio data and metadata.
        """
        ...

    @abstractmethod
    def list_voices(
        self,
        language_code: str | None = None,
        search: str | None = None,
    ) -> list[VoiceInfo]:
        """List available voices.

        Args:
            language_code: Filter by language code.
            search: Search query to filter voices.

        Returns:
            List of VoiceInfo objects.
        """
        ...

    def list_models(self) -> list[str] | None:
        """Return live-discovered TTS model IDs from the provider's API.

        Returns:
            List of model IDs, or None if the provider has no model-listing
            endpoint (e.g. Google Cloud TTS). Default: None.
        """
        return None

    def validate_params(self, model: str | None = None, audio_format: str | None = None) -> None:
        """Validate parameters against provider capabilities.

        Raises:
            ValueError: If any parameter is invalid.
        """
        caps = self.capabilities

        if model is not None and model not in caps.models:
            raise ValueError(
                f"Invalid model '{model}' for {self.name}. "
                f"Must be one of: {caps.models}"
            )

        if audio_format is not None and audio_format not in caps.audio_formats:
            raise ValueError(
                f"Invalid audio format '{audio_format}' for {self.name}. "
                f"Must be one of: {caps.audio_formats}"
            )

    def _get_api_key(self, env_keys: list[str]) -> str:
        """Get API key from stored value or environment variables.

        Args:
            env_keys: List of environment variable names to check.

        Returns:
            The API key.

        Raises:
            ValueError: If no API key is found.
        """
        if self._api_key:
            return self._api_key

        for key in env_keys:
            value = os.environ.get(key)
            if value:
                return value

        raise ValueError(
            f"API key required for {self.name}. "
            f"Set one of {env_keys} environment variables, "
            "or pass api_key parameter."
        )
