"""Tests for tts.providers.openai — OpenAIProvider with mocked SDK."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from tts.providers.openai import OpenAIProvider


@pytest.fixture
def provider() -> OpenAIProvider:
    return OpenAIProvider(api_key="test-key")


class TestOpenAICapabilities:
    def test_name(self, provider):
        assert provider.name == "openai"

    def test_models(self, provider):
        caps = provider.capabilities
        assert "gpt-4o-mini-tts" in caps.models
        assert "tts-1-hd" in caps.models
        assert "tts-1" in caps.models
        assert caps.default_model == "gpt-4o-mini-tts"

    def test_formats(self, provider):
        caps = provider.capabilities
        assert "mp3" in caps.audio_formats
        assert "opus" in caps.audio_formats
        assert caps.default_audio_format == "mp3"

    def test_voice_prompt_support(self, provider):
        assert provider.capabilities.supports_voice_prompt is True

    def test_no_prosody_context(self, provider):
        assert provider.capabilities.supports_prosody_context is False

    def test_no_ssml(self, provider):
        assert provider.capabilities.supports_ssml is False


class TestOpenAIGenerateAudio:
    def test_basic_generation(self, provider):
        mock_client = MagicMock()
        mock_client.audio.speech.create.return_value = SimpleNamespace(content=b"audio-bytes")
        provider._client = mock_client

        result = provider.generate_audio(text="Hello", voice_id="alloy")

        assert result.audio_data == b"audio-bytes"
        assert result.provider == "openai"
        assert result.mime_type == "audio/mpeg"
        mock_client.audio.speech.create.assert_called_once()

    def test_uses_default_model(self, provider):
        mock_client = MagicMock()
        mock_client.audio.speech.create.return_value = SimpleNamespace(content=b"a")
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="alloy")

        assert result.model == "gpt-4o-mini-tts"

    def test_custom_model(self, provider):
        mock_client = MagicMock()
        mock_client.audio.speech.create.return_value = SimpleNamespace(content=b"a")
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="alloy", model="tts-1-hd")

        assert result.model == "tts-1-hd"

    def test_invalid_model_raises(self, provider):
        with pytest.raises(ValueError, match="Invalid model"):
            provider.generate_audio(text="Hi", voice_id="alloy", model="bad-model")

    def test_invalid_format_raises(self, provider):
        with pytest.raises(ValueError, match="Invalid audio format"):
            provider.generate_audio(text="Hi", voice_id="alloy", audio_format="bogus")

    def test_prompt_forwarded_as_instructions(self, provider):
        mock_client = MagicMock()
        mock_client.audio.speech.create.return_value = SimpleNamespace(content=b"a")
        provider._client = mock_client

        provider.generate_audio(
            text="Hi", voice_id="alloy",
            prompt="Speak like a friendly librarian",
        )

        call_kwargs = mock_client.audio.speech.create.call_args[1]
        assert call_kwargs["instructions"] == "Speak like a friendly librarian"

    def test_prompt_ignored_for_legacy_tts1(self, provider):
        mock_client = MagicMock()
        mock_client.audio.speech.create.return_value = SimpleNamespace(content=b"a")
        provider._client = mock_client

        provider.generate_audio(
            text="Hi", voice_id="alloy", model="tts-1",
            prompt="Speak like a librarian",
        )

        call_kwargs = mock_client.audio.speech.create.call_args[1]
        assert "instructions" not in call_kwargs

    def test_response_format_forwarded(self, provider):
        mock_client = MagicMock()
        mock_client.audio.speech.create.return_value = SimpleNamespace(content=b"a")
        provider._client = mock_client

        provider.generate_audio(text="Hi", voice_id="alloy", audio_format="opus")

        call_kwargs = mock_client.audio.speech.create.call_args[1]
        assert call_kwargs["response_format"] == "opus"

    def test_metadata_includes_voice_and_format(self, provider):
        mock_client = MagicMock()
        mock_client.audio.speech.create.return_value = SimpleNamespace(content=b"a")
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="nova")

        assert result.metadata["voice"] == "nova"
        assert result.metadata["audio_format"] == "mp3"


class TestOpenAIListVoices:
    def test_returns_documented_voices(self, provider):
        voices = provider.list_voices()
        ids = [v.voice_id for v in voices]
        assert "alloy" in ids
        assert "shimmer" in ids
        # All entries are attributed to this provider
        for v in voices:
            assert v.provider == "openai"

    def test_search_filter(self, provider):
        voices = provider.list_voices(search="shim")
        ids = [v.voice_id for v in voices]
        assert ids == ["shimmer"]

    def test_search_case_insensitive(self, provider):
        voices = provider.list_voices(search="ALLOY")
        assert any(v.voice_id == "alloy" for v in voices)


class TestOpenAIListModels:
    def test_filters_to_tts_models(self, provider):
        mock_client = MagicMock()
        mock_client.models.list.return_value = SimpleNamespace(
            data=[
                SimpleNamespace(id="gpt-4o-mini-tts"),
                SimpleNamespace(id="gpt-4o"),
                SimpleNamespace(id="tts-1"),
                SimpleNamespace(id="tts-1-hd"),
                SimpleNamespace(id="text-embedding-3-small"),
            ]
        )
        provider._client = mock_client

        models = provider.list_models()

        assert sorted(models) == sorted(["gpt-4o-mini-tts", "tts-1", "tts-1-hd"])


class TestOpenAIGetClient:
    def test_lazy_init(self, provider):
        assert provider._client is None

    @patch("tts.providers.openai.OpenAI")
    def test_creates_client_with_api_key(self, mock_cls, provider):
        mock_cls.return_value = MagicMock()
        client = provider._get_client()
        mock_cls.assert_called_once_with(api_key="test-key")
        assert client is not None

    @patch("tts.providers.openai.OpenAI")
    def test_caches_client(self, mock_cls, provider):
        mock_cls.return_value = MagicMock()
        c1 = provider._get_client()
        c2 = provider._get_client()
        assert c1 is c2
        mock_cls.assert_called_once()
