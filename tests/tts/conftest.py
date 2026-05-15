"""Shared fixtures for tts tests."""

import pytest

from tts.models import ProviderCapabilities, TTSResult, VoiceInfo


@pytest.fixture
def elevenlabs_capabilities() -> ProviderCapabilities:
    return ProviderCapabilities(
        models=[
            "eleven_v3",
            "eleven_multilingual_v2",
            "eleven_turbo_v2_5",
            "eleven_flash_v2_5",
            "eleven_turbo_v2",
        ],
        default_model="eleven_multilingual_v2",
        audio_formats=["mp3_44100_128", "mp3_22050_32", "pcm_16000", "pcm_22050"],
        default_audio_format="mp3_44100_128",
        max_text_bytes=5000,
        supports_prosody_context=True,
        supports_voice_prompt=False,
        supports_ssml=False,
    )


@pytest.fixture
def google_capabilities() -> ProviderCapabilities:
    return ProviderCapabilities(
        models=[
            "chirp3-hd",
            "gemini-2.5-flash-tts",
            "gemini-2.5-pro-tts",
            "gemini-3.1-flash-tts",
        ],
        default_model="chirp3-hd",
        audio_formats=["MP3", "LINEAR16", "OGG_OPUS", "MULAW", "ALAW"],
        default_audio_format="MP3",
        max_text_bytes=4000,
        supports_prosody_context=False,
        supports_voice_prompt=True,
        supports_ssml=True,
    )


@pytest.fixture
def openai_capabilities() -> ProviderCapabilities:
    return ProviderCapabilities(
        models=["gpt-4o-mini-tts", "tts-1-hd", "tts-1"],
        default_model="gpt-4o-mini-tts",
        audio_formats=["mp3", "opus", "aac", "flac", "wav", "pcm"],
        default_audio_format="mp3",
        max_text_bytes=4096,
        supports_prosody_context=False,
        supports_voice_prompt=True,
        supports_ssml=False,
    )


@pytest.fixture
def sample_tts_result() -> TTSResult:
    return TTSResult(
        audio_data=b"\xff\xfb\x90\x00" * 100,
        mime_type="audio/mpeg",
        provider="test",
        model="test-model",
        metadata={"audio_format": "mp3"},
    )


@pytest.fixture
def sample_voice() -> VoiceInfo:
    return VoiceInfo(
        voice_id="abc123",
        name="Test Voice",
        provider="test",
        category="premade",
        labels={"gender": "female", "accent": "british"},
        language_codes=["en-US", "en-GB"],
    )
