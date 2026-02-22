"""Multi-provider text-to-speech package."""

from .client import TTSClient
from .models import ProviderCapabilities, TTSResult, VoiceInfo
from .providers import get_provider, list_providers
from .text_utils import split_text_into_chunks, strip_markdown

__all__ = [
    "TTSClient",
    "TTSResult",
    "VoiceInfo",
    "ProviderCapabilities",
    "get_provider",
    "list_providers",
    "split_text_into_chunks",
    "strip_markdown",
]
