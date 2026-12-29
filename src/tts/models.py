"""Data models for TTS providers."""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

# What a provider counts when it limits the text of one request.
TextUnit = Literal["bytes", "characters"]


class VoiceInfo(BaseModel):
    """Information about a TTS voice."""

    voice_id: str = Field(description="Unique voice identifier")
    name: str = Field(description="Voice name")
    provider: str = Field(default="", description="Provider name (elevenlabs, google)")
    category: str | None = Field(default=None, description="Voice category (e.g., premade, cloned)")
    labels: dict[str, str] = Field(default_factory=dict, description="Voice labels (accent, gender, etc.)")
    language_codes: list[str] = Field(default_factory=list, description="Supported language codes")


@dataclass
class TTSResult:
    """Result of a TTS generation request."""

    audio_data: bytes
    mime_type: str
    provider: str
    model: str
    metadata: dict = field(default_factory=dict)


@dataclass
class ProviderCapabilities:
    """Capabilities and constraints for a TTS provider."""

    models: list[str]
    default_model: str
    audio_formats: list[str]
    default_audio_format: str
    max_text_length: int  # per request, in text_length_unit
    text_length_unit: TextUnit
    supports_prosody_context: bool
    supports_voice_prompt: bool
    supports_ssml: bool
    supports_speed: bool = False  # speaking rate as a number, 1.0 = normal
