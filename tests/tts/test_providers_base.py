"""Tests for tts.providers.base — BaseTTSProvider helpers."""

import os
from unittest.mock import patch

import pytest

from tts.models import ProviderCapabilities, TTSResult, VoiceInfo
from tts.providers.base import BaseTTSProvider


class ConcreteProvider(BaseTTSProvider):
    """Minimal concrete subclass for testing abstract base."""

    @property
    def name(self) -> str:
        return "test-provider"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            models=["model-a", "model-b"],
            default_model="model-a",
            audio_formats=["mp3", "wav"],
            default_audio_format="mp3",
            max_text_length=1000,
            text_length_unit="characters",
            supports_prosody_context=False,
            supports_voice_prompt=False,
            supports_ssml=False,
        )

    def generate_audio(self, text, voice_id, **kwargs) -> TTSResult:
        return TTSResult(
            audio_data=b"audio", mime_type="audio/mpeg",
            provider=self.name, model="model-a",
        )

    def list_voices(self, language_code=None, search=None) -> list[VoiceInfo]:
        return []


class TestValidateParams:
    def test_valid_model_and_format(self):
        p = ConcreteProvider()
        p.validate_params(model="model-a", audio_format="mp3")  # should not raise

    def test_none_model_accepted(self):
        p = ConcreteProvider()
        p.validate_params(model=None, audio_format=None)

    def test_invalid_model(self):
        p = ConcreteProvider()
        with pytest.raises(ValueError, match="Invalid model"):
            p.validate_params(model="nonexistent")

    def test_invalid_audio_format(self):
        p = ConcreteProvider()
        with pytest.raises(ValueError, match="Invalid audio format"):
            p.validate_params(audio_format="flac")


class TestGetApiKey:
    def test_returns_stored_key(self):
        p = ConcreteProvider(api_key="stored-key")
        assert p._get_api_key(["SOME_VAR"]) == "stored-key"

    def test_falls_back_to_env_var(self):
        p = ConcreteProvider()
        with patch.dict(os.environ, {"MY_KEY": "env-value"}):
            assert p._get_api_key(["MY_KEY"]) == "env-value"

    def test_tries_multiple_env_vars(self):
        p = ConcreteProvider()
        with patch.dict(os.environ, {"SECOND_KEY": "found"}, clear=False):
            # First key not set, second is
            result = p._get_api_key(["MISSING_KEY", "SECOND_KEY"])
            assert result == "found"

    def test_raises_when_no_key(self):
        p = ConcreteProvider()
        with patch.dict(os.environ, {}, clear=True), pytest.raises(ValueError, match="API key required"):
            p._get_api_key(["NOPE"])

    def test_stored_key_takes_precedence_over_env(self):
        p = ConcreteProvider(api_key="stored")
        with patch.dict(os.environ, {"MY_KEY": "env"}):
            assert p._get_api_key(["MY_KEY"]) == "stored"
