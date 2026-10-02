"""Multi-provider text-to-speech package."""

from .client import TTSClient
from .models import ProviderCapabilities, TTSResult, VoiceInfo
from .providers import get_provider, list_providers
from .script import LineTiming, ScriptLine, SilenceTrim, TimedTrack, synthesize_script
from .text_utils import split_text_into_chunks, strip_markdown

__all__ = [
    "TTSClient",
    "TTSResult",
    "VoiceInfo",
    "ProviderCapabilities",
    "get_provider",
    "list_providers",
    "ScriptLine",
    "SilenceTrim",
    "LineTiming",
    "TimedTrack",
    "synthesize_script",
    "split_text_into_chunks",
    "strip_markdown",
]
