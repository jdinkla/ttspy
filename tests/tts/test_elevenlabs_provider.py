"""Tests for tts.providers.elevenlabs — ElevenLabsProvider with mocked SDK."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from elevenlabs import VoiceSettings

from tts.providers.elevenlabs import ElevenLabsProvider


@pytest.fixture
def provider() -> ElevenLabsProvider:
    return ElevenLabsProvider(api_key="test-key")


class TestElevenLabsCapabilities:
    def test_name(self, provider):
        assert provider.name == "elevenlabs"

    def test_models(self, provider):
        caps = provider.capabilities
        assert "eleven_multilingual_v2" in caps.models
        assert caps.default_model == "eleven_v4"
        assert "eleven_turbo_v2_5" not in caps.models

    def test_formats(self, provider):
        caps = provider.capabilities
        assert "mp3_44100_128" in caps.audio_formats
        assert "wav_44100" in caps.audio_formats

    def test_prosody_support(self, provider):
        assert provider.capabilities.supports_prosody_context is True

    def test_no_voice_prompt(self, provider):
        assert provider.capabilities.supports_voice_prompt is False


class TestElevenLabsGenerateAudio:
    def test_basic_generation(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"chunk1", b"chunk2"])
        provider._client = mock_client

        result = provider.generate_audio(text="Hello", voice_id="voice1")

        assert result.audio_data == b"chunk1chunk2"
        assert result.provider == "elevenlabs"
        assert result.mime_type == "audio/mpeg"
        mock_client.text_to_speech.convert.assert_called_once()

    def test_uses_default_model(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"audio"])
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="v1")

        assert result.model == "eleven_v4"

    def test_custom_model(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"audio"])
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="v1", model="eleven_flash_v2_5")

        assert result.model == "eleven_flash_v2_5"

    def test_invalid_model_raises(self, provider):
        with pytest.raises(ValueError, match="Invalid model"):
            provider.generate_audio(text="Hi", voice_id="v1", model="bad-model")

    def test_prosody_context_passed(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"audio"])
        provider._client = mock_client

        provider.generate_audio(
            text="Middle", voice_id="v1",
            previous_text="Before", next_text="After",
        )

        call_kwargs = mock_client.text_to_speech.convert.call_args[1]
        assert call_kwargs["previous_text"] == "Before"
        assert call_kwargs["next_text"] == "After"

    def test_prosody_context_omitted_when_none(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"audio"])
        provider._client = mock_client

        provider.generate_audio(text="Solo", voice_id="v1")

        call_kwargs = mock_client.text_to_speech.convert.call_args[1]
        assert "previous_text" not in call_kwargs
        assert "next_text" not in call_kwargs

    def test_speed_keeps_the_voices_own_settings(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"audio"])
        mock_client.voices.settings.get.return_value = VoiceSettings(stability=0.4, style=0.05, speed=0.97)
        provider._client = mock_client

        provider.generate_audio(text="Hi", voice_id="v1", speed=0.8)

        sent = mock_client.text_to_speech.convert.call_args[1]["voice_settings"]
        assert (sent.stability, sent.style, sent.speed) == (0.4, 0.05, 0.8)

    def test_no_voice_settings_without_speed(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"audio"])
        provider._client = mock_client

        provider.generate_audio(text="Hi", voice_id="v1")

        assert "voice_settings" not in mock_client.text_to_speech.convert.call_args[1]
        mock_client.voices.settings.get.assert_not_called()

    def test_metadata_includes_format(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"audio"])
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="v1")

        assert result.metadata["audio_format"] == "mp3_44100_128"

    def test_wav_format_has_wav_mime_type(self, provider):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"RIFF"])
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="v1", audio_format="wav_44100")

        assert result.mime_type == "audio/wav"
        assert mock_client.text_to_speech.convert.call_args.kwargs["output_format"] == "wav_44100"


class TestElevenLabsListVoices:
    def test_list_voices(self, provider):
        mock_voice = SimpleNamespace(
            voice_id="vid1", name="Sarah", category="premade", labels={"gender": "female"},
        )
        mock_client = MagicMock()
        mock_client.voices.search.return_value = SimpleNamespace(voices=[mock_voice])
        provider._client = mock_client

        voices = provider.list_voices()

        assert len(voices) == 1
        assert voices[0].voice_id == "vid1"
        assert voices[0].name == "Sarah"
        assert voices[0].provider == "elevenlabs"

    def test_list_voices_with_search(self, provider):
        mock_client = MagicMock()
        mock_client.voices.search.return_value = SimpleNamespace(voices=[])
        provider._client = mock_client

        provider.list_voices(search="sarah")

        mock_client.voices.search.assert_called_once_with(search="sarah", page_size=100)

    def test_list_voices_without_search(self, provider):
        mock_client = MagicMock()
        mock_client.voices.search.return_value = SimpleNamespace(voices=[])
        provider._client = mock_client

        provider.list_voices()

        mock_client.voices.search.assert_called_once_with(page_size=100)

    def test_handles_none_labels(self, provider):
        mock_voice = SimpleNamespace(
            voice_id="v1", name="V", category="premade", labels=None,
        )
        mock_client = MagicMock()
        mock_client.voices.search.return_value = SimpleNamespace(voices=[mock_voice])
        provider._client = mock_client

        voices = provider.list_voices()

        assert voices[0].labels == {}


class TestElevenLabsGetClient:
    def test_lazy_init(self, provider):
        assert provider._client is None

    @patch("tts.providers.elevenlabs.ElevenLabs")
    def test_creates_client_with_api_key(self, mock_cls, provider):
        mock_cls.return_value = MagicMock()
        client = provider._get_client()
        mock_cls.assert_called_once_with(api_key="test-key")
        assert client is not None

    @patch("tts.providers.elevenlabs.ElevenLabs")
    def test_caches_client(self, mock_cls, provider):
        mock_cls.return_value = MagicMock()
        c1 = provider._get_client()
        c2 = provider._get_client()
        assert c1 is c2
        mock_cls.assert_called_once()
