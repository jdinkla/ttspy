"""Tests for tts.providers.google — GoogleTTSProvider with mocked SDK."""

import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from tts.providers.google import GoogleTTSProvider, _VOICE_SHORT_NAMES


@pytest.fixture
def provider() -> GoogleTTSProvider:
    return GoogleTTSProvider(api_key="test-google-key")


class TestGoogleCapabilities:
    def test_name(self, provider):
        assert provider.name == "google"

    def test_models(self, provider):
        caps = provider.capabilities
        assert "chirp3-hd" in caps.models
        assert "gemini-2.5-flash-tts" in caps.models
        assert caps.default_model == "chirp3-hd"

    def test_formats(self, provider):
        caps = provider.capabilities
        assert "MP3" in caps.audio_formats
        assert "OGG_OPUS" in caps.audio_formats

    def test_voice_prompt_support(self, provider):
        assert provider.capabilities.supports_voice_prompt is True

    def test_no_prosody(self, provider):
        assert provider.capabilities.supports_prosody_context is False


class TestBuildVoiceName:
    def test_chirp3_short_name(self, provider):
        result = provider._build_voice_name("Charon", "chirp3-hd", "en-US")
        assert result == "en-US-Chirp3-HD-Charon"

    def test_chirp3_already_prefixed(self, provider):
        result = provider._build_voice_name("en-US-Chirp3-HD-Charon", "chirp3-hd", "en-US")
        assert result == "en-US-Chirp3-HD-Charon"

    def test_gemini_uses_short_name(self, provider):
        result = provider._build_voice_name("Charon", "gemini-2.5-flash-tts", "en-US")
        assert result == "Charon"

    def test_chirp3_different_language(self, provider):
        result = provider._build_voice_name("Kore", "chirp3-hd", "de-DE")
        assert result == "de-DE-Chirp3-HD-Kore"


class TestAudioEncoding:
    @pytest.mark.parametrize("fmt,expected_name", [
        ("MP3", "MP3"),
        ("LINEAR16", "LINEAR16"),
        ("OGG_OPUS", "OGG_OPUS"),
        ("MULAW", "MULAW"),
        ("ALAW", "ALAW"),
    ])
    def test_known_formats(self, provider, fmt, expected_name):
        enc = provider._audio_encoding(fmt)
        assert enc.name == expected_name

    def test_unknown_format_defaults_to_mp3(self, provider):
        enc = provider._audio_encoding("FLAC")
        assert enc.name == "MP3"


class TestMimeType:
    @pytest.mark.parametrize("fmt,expected", [
        ("MP3", "audio/mpeg"),
        ("LINEAR16", "audio/wav"),
        ("OGG_OPUS", "audio/ogg"),
        ("MULAW", "audio/basic"),
        ("ALAW", "audio/basic"),
    ])
    def test_known_formats(self, provider, fmt, expected):
        assert provider._mime_type(fmt) == expected

    def test_unknown_defaults_to_mpeg(self, provider):
        assert provider._mime_type("FLAC") == "audio/mpeg"


class TestGoogleGenerateAudio:
    def test_chirp3_generation(self, provider):
        mock_client = MagicMock()
        mock_client.synthesize_speech.return_value = SimpleNamespace(audio_content=b"audio-data")
        provider._client = mock_client

        result = provider.generate_audio(text="Hello", voice_id="Charon")

        assert result.audio_data == b"audio-data"
        assert result.provider == "google"
        assert result.model == "chirp3-hd"
        assert result.mime_type == "audio/mpeg"
        mock_client.synthesize_speech.assert_called_once()

    def test_gemini_with_prompt(self, provider):
        mock_client = MagicMock()
        mock_client.synthesize_speech.return_value = SimpleNamespace(audio_content=b"data")
        provider._client = mock_client

        result = provider.generate_audio(
            text="Hello", voice_id="Charon",
            model="gemini-2.5-flash-tts", prompt="Speak cheerfully",
        )

        assert result.model == "gemini-2.5-flash-tts"
        assert result.metadata["prompt"] == "Speak cheerfully"

    def test_default_language_code(self, provider):
        mock_client = MagicMock()
        mock_client.synthesize_speech.return_value = SimpleNamespace(audio_content=b"data")
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="Kore")

        assert result.metadata["language_code"] == "en-US"

    def test_custom_language_code(self, provider):
        mock_client = MagicMock()
        mock_client.synthesize_speech.return_value = SimpleNamespace(audio_content=b"data")
        provider._client = mock_client

        result = provider.generate_audio(text="Hallo", voice_id="Kore", language_code="de-DE")

        assert result.metadata["language_code"] == "de-DE"

    def test_invalid_model_raises(self, provider):
        with pytest.raises(ValueError, match="Invalid model"):
            provider.generate_audio(text="Hi", voice_id="v1", model="bad")

    def test_metadata_includes_voice_name(self, provider):
        mock_client = MagicMock()
        mock_client.synthesize_speech.return_value = SimpleNamespace(audio_content=b"data")
        provider._client = mock_client

        result = provider.generate_audio(text="Hi", voice_id="Charon")

        assert result.metadata["voice_name"] == "en-US-Chirp3-HD-Charon"


class TestGoogleGetClient:
    def test_lazy_init(self, provider):
        assert provider._client is None

    @patch("tts.providers.google.tts.TextToSpeechClient")
    def test_api_key_auth(self, mock_cls, provider):
        mock_cls.return_value = MagicMock()
        client = provider._get_client()
        mock_cls.assert_called_once()
        assert client is not None

    @patch("tts.providers.google.tts.TextToSpeechClient")
    def test_caches_client(self, mock_cls, provider):
        mock_cls.return_value = MagicMock()
        c1 = provider._get_client()
        c2 = provider._get_client()
        assert c1 is c2
        mock_cls.assert_called_once()

    @patch("tts.providers.google.tts.TextToSpeechClient")
    def test_adc_fallback(self, mock_cls):
        """When no API key, falls back to GOOGLE_APPLICATION_CREDENTIALS."""
        p = GoogleTTSProvider()  # No api_key
        env = {"GOOGLE_APPLICATION_CREDENTIALS": "/path/to/creds.json"}
        with patch.dict(os.environ, env, clear=True):
            mock_cls.return_value = MagicMock()
            client = p._get_client()
            # ADC path: called without client_options
            mock_cls.assert_called_once_with()

    def test_no_credentials_raises(self):
        p = GoogleTTSProvider()  # No api_key
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="requires authentication"):
                p._get_client()


class TestGoogleListVoices:
    def _make_voice(self, name, language_codes=None, ssml_gender=1):
        return SimpleNamespace(
            name=name,
            language_codes=language_codes or ["en-US"],
            ssml_gender=ssml_gender,
        )

    def test_filters_chirp3_voices(self, provider):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = SimpleNamespace(voices=[
            self._make_voice("en-US-Chirp3-HD-Charon"),
            self._make_voice("en-US-Standard-A"),  # should be filtered out
        ])
        provider._client = mock_client

        voices = provider.list_voices()

        assert len(voices) == 1
        assert voices[0].voice_id == "Charon"

    def test_filters_gemini_voices(self, provider):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = SimpleNamespace(voices=[
            self._make_voice("Aoede"),
            self._make_voice("SomeOtherVoice"),
        ])
        provider._client = mock_client

        voices = provider.list_voices()

        assert len(voices) == 1
        assert voices[0].voice_id == "Aoede"

    def test_deduplicates(self, provider):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = SimpleNamespace(voices=[
            self._make_voice("en-US-Chirp3-HD-Charon"),
            self._make_voice("en-US-Chirp3-HD-Charon"),  # duplicate
        ])
        provider._client = mock_client

        voices = provider.list_voices()

        assert len(voices) == 1

    def test_search_filter(self, provider):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = SimpleNamespace(voices=[
            self._make_voice("en-US-Chirp3-HD-Charon"),
            self._make_voice("en-US-Chirp3-HD-Kore"),
        ])
        provider._client = mock_client

        voices = provider.list_voices(search="Kore")

        assert len(voices) == 1
        assert voices[0].voice_id == "Kore"

    def test_language_code_filter(self, provider):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = SimpleNamespace(voices=[])
        provider._client = mock_client

        provider.list_voices(language_code="de-DE")

        mock_client.list_voices.assert_called_once_with(language_code="de-DE")

    def test_empty_result(self, provider):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = SimpleNamespace(voices=[])
        provider._client = mock_client

        assert provider.list_voices() == []
