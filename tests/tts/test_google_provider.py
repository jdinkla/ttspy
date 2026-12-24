"""Tests for tts.providers.google — GoogleTTSProvider with mocked SDK."""

import base64
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest

from tts.providers.google import GoogleTTSProvider, _uses_gemini_api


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
            p._get_client()
            # ADC path: called without client_options
            mock_cls.assert_called_once_with()

    def test_no_credentials_raises(self):
        p = GoogleTTSProvider()  # No api_key
        with patch.dict(os.environ, {}, clear=True), pytest.raises(ValueError, match="requires authentication"):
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


class TestGeminiApi:
    """Gemini 3.8+ goes through the Gemini API instead of Cloud TTS."""

    MODEL = "gemini-3.8-flash-tts"

    def _response(self, finish_reason="STOP", status=200):
        data = base64.b64encode(b"RIFF-audio").decode()
        body = {"candidates": [{
            "finishReason": finish_reason,
            "content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": data}}]},
        }]}
        return httpx.Response(status, json=body)

    @pytest.mark.parametrize("model,expected", [
        ("gemini-3.8-flash-tts", True),
        ("gemini-9.9-flash-tts", True),
        ("gemini-2.5-flash-tts", False),
        ("gemini-3.1-flash-tts-preview", False),
        ("chirp3-hd", False),
    ])
    def test_routing(self, model, expected):
        assert _uses_gemini_api(model) is expected

    @patch("tts.providers.google.httpx.post")
    def test_style_is_not_part_of_the_spoken_text(self, post, provider):
        post.return_value = self._response()
        result = provider.generate_audio(
            text="Hallo", voice_id="Kore", model=self.MODEL, prompt="dry", language_code="de-DE",
        )
        assert result.audio_data == b"RIFF-audio"
        assert result.mime_type == "audio/wav"
        body = post.call_args[1]["json"]
        assert body["contents"][0]["parts"] == [{"text": "Hallo", "speechMetadata": {"style": "dry"}}]
        assert body["generationConfig"]["speechConfig"]["languageCode"] == "de-DE"
        assert provider._client is None  # Cloud TTS not involved

    @patch("tts.providers.google.httpx.post")
    def test_no_style_or_language_sent_by_default(self, post, provider):
        post.return_value = self._response()
        provider.generate_audio(text="Hi", voice_id="Kore", model=self.MODEL)
        body = post.call_args[1]["json"]
        assert body["contents"][0]["parts"] == [{"text": "Hi"}]
        assert "languageCode" not in body["generationConfig"]["speechConfig"]

    @patch("tts.providers.google.httpx.post")
    def test_mp3_is_rejected_before_the_call(self, post, provider):
        with pytest.raises(ValueError, match="LINEAR16"):
            provider.generate_audio(text="Hi", voice_id="Kore", model=self.MODEL, audio_format="MP3")
        post.assert_not_called()

    @patch("tts.providers.google.httpx.post")
    def test_cut_off_audio_raises(self, post, provider):
        post.return_value = self._response(finish_reason="MAX_TOKENS")
        with pytest.raises(RuntimeError, match="MAX_TOKENS"):
            provider.generate_audio(text="Hi", voice_id="Kore", model=self.MODEL)

    @patch("tts.providers.google.httpx.post")
    def test_http_error_raises_without_the_key(self, post, provider):
        post.return_value = self._response(status=400)
        with pytest.raises(RuntimeError, match="400") as exc:
            provider.generate_audio(text="Hi", voice_id="Kore", model=self.MODEL)
        assert "test-google-key" not in str(exc.value)

    def test_needs_an_api_key(self):
        env = {"GOOGLE_APPLICATION_CREDENTIALS": "/path/to/creds.json"}
        with patch.dict(os.environ, env, clear=True), pytest.raises(ValueError, match="GOOGLE_API_KEY"):
            GoogleTTSProvider().generate_audio(text="Hi", voice_id="Kore", model=self.MODEL)
