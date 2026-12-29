"""Tests for tts.client — TTSClient with mocked provider."""

import io
import wave
from unittest.mock import MagicMock

import pytest

from tts.client import TTSClient, join_audio
from tts.models import ProviderCapabilities, TTSResult, VoiceInfo
from tts.providers import get_provider


def _make_provider(
    prosody: bool = False,
    voice_prompt: bool = False,
    max_text_length: int = 5000,
    text_length_unit: str = "characters",
) -> MagicMock:
    """Create a mock provider with configurable capabilities."""
    provider = MagicMock()
    provider.name = "mock"
    provider.capabilities = ProviderCapabilities(
        models=["default-model"],
        default_model="default-model",
        audio_formats=["mp3"],
        default_audio_format="mp3",
        max_text_length=max_text_length,
        text_length_unit=text_length_unit,
        supports_prosody_context=prosody,
        supports_voice_prompt=voice_prompt,
        supports_ssml=False,
    )
    provider.generate_audio.return_value = TTSResult(
        audio_data=b"fake-audio",
        mime_type="audio/mpeg",
        provider="mock",
        model="default-model",
        metadata={"audio_format": "mp3"},
    )
    provider.list_voices.return_value = [
        VoiceInfo(voice_id="v1", name="Voice One", provider="mock"),
    ]
    return provider


class TestTTSClientInit:
    def test_defaults(self):
        client = TTSClient()
        assert client._provider_name == "elevenlabs"
        assert client._provider is None
        assert client.usage_log is None

    def test_custom_provider(self):
        client = TTSClient(provider="google", api_key="key")
        assert client._provider_name == "google"
        assert client._api_key == "key"

    def test_lazy_provider(self):
        client = TTSClient()
        assert client._provider is None


class TestTTSClientListVoices:
    def test_delegates_to_provider(self):
        client = TTSClient()
        mock_provider = _make_provider()
        client._provider = mock_provider

        voices = client.list_voices(search="test", language_code="en-US")

        mock_provider.list_voices.assert_called_once_with(
            language_code="en-US", search="test",
        )
        assert len(voices) == 1


class TestTTSClientGenerateAudio:
    def test_basic_generation(self):
        client = TTSClient()
        mock_provider = _make_provider()
        client._provider = mock_provider

        result = client.generate_audio(text="Hello", voice_id="v1")

        assert result.audio_data == b"fake-audio"
        mock_provider.generate_audio.assert_called_once()

    def test_prosody_context_passed_when_supported(self):
        client = TTSClient()
        mock_provider = _make_provider(prosody=True)
        client._provider = mock_provider

        client.generate_audio(
            text="Middle", voice_id="v1",
            previous_text="Before", next_text="After",
        )

        call_kwargs = mock_provider.generate_audio.call_args[1]
        assert call_kwargs["previous_text"] == "Before"
        assert call_kwargs["next_text"] == "After"

    def test_speed_passed_when_supported(self):
        client = TTSClient()
        client._provider = mock_provider = _make_provider()
        mock_provider.capabilities.supports_speed = True

        client.generate_audio(text="Slow", voice_id="v1", speed=0.8)

        assert mock_provider.generate_audio.call_args[1]["speed"] == 0.8

    def test_speed_raises_when_unsupported(self):
        client = TTSClient(provider="google")
        client._provider = mock_provider = _make_provider()

        with pytest.raises(ValueError, match="no speed setting"):
            client.generate_audio(text="Slow", voice_id="v1", speed=0.8)
        mock_provider.generate_audio.assert_not_called()

    def test_prosody_context_omitted_when_unsupported(self):
        client = TTSClient()
        mock_provider = _make_provider(prosody=False)
        client._provider = mock_provider

        client.generate_audio(
            text="Solo", voice_id="v1",
            previous_text="Before", next_text="After",
        )

        call_kwargs = mock_provider.generate_audio.call_args[1]
        assert "previous_text" not in call_kwargs
        assert "next_text" not in call_kwargs

    def test_voice_prompt_passed_when_supported(self):
        client = TTSClient()
        mock_provider = _make_provider(voice_prompt=True)
        client._provider = mock_provider

        client.generate_audio(text="Hi", voice_id="v1", prompt="Cheerful")

        call_kwargs = mock_provider.generate_audio.call_args[1]
        assert call_kwargs["prompt"] == "Cheerful"

    def test_voice_prompt_omitted_when_unsupported(self):
        client = TTSClient()
        mock_provider = _make_provider(voice_prompt=False)
        client._provider = mock_provider

        client.generate_audio(text="Hi", voice_id="v1", prompt="Cheerful")

        call_kwargs = mock_provider.generate_audio.call_args[1]
        assert "prompt" not in call_kwargs

    def test_language_code_passed(self):
        client = TTSClient()
        mock_provider = _make_provider()
        client._provider = mock_provider

        client.generate_audio(text="Hallo", voice_id="v1", language_code="de-DE")

        call_kwargs = mock_provider.generate_audio.call_args[1]
        assert call_kwargs["language_code"] == "de-DE"


class TestTTSClientLogUsage:
    def test_no_logging_when_disabled(self):
        client = TTSClient(usage_log=None)
        mock_provider = _make_provider()
        client._provider = mock_provider

        # Should not raise even with no usage_log
        client.generate_audio(text="Hi", voice_id="v1")

    def test_logs_when_enabled(self, tmp_path):
        log_path = tmp_path / "usage.jsonl"
        client = TTSClient(usage_log=log_path)
        mock_provider = _make_provider()
        client._provider = mock_provider

        client.generate_audio(text="Hello world", voice_id="v1")

        assert log_path.exists()
        import json
        entry = json.loads(log_path.read_text().strip())
        assert entry["provider"] == "mock"
        assert entry["method"] == "generate_audio"
        assert entry["voice_id"] == "v1"


class TestTTSClientGenerateFile:
    def test_single_chunk(self, tmp_path):
        client = TTSClient()
        mock_provider = _make_provider(max_text_length=5000)
        client._provider = mock_provider

        text_file = tmp_path / "input.md"
        text_file.write_text("# Title\n\nJust a short paragraph.")
        output_file = tmp_path / "out" / "audio.mp3"

        result = client.generate_file(text_file, output_file, voice_id="v1")

        assert result == output_file
        assert output_file.exists()
        assert output_file.read_bytes() == b"fake-audio"

    def test_multiple_chunks(self, tmp_path):
        client = TTSClient()
        mock_provider = _make_provider(max_text_length=30, prosody=True)
        # Return different audio for each chunk
        mock_provider.generate_audio.side_effect = [
            TTSResult(audio_data=b"part1", mime_type="audio/mpeg", provider="mock", model="m"),
            TTSResult(audio_data=b"part2", mime_type="audio/mpeg", provider="mock", model="m"),
        ]
        client._provider = mock_provider

        text_file = tmp_path / "input.txt"
        text_file.write_text("First paragraph here.\n\nSecond paragraph here.")
        output_file = tmp_path / "audio.mp3"

        client.generate_file(text_file, output_file, voice_id="v1")

        assert output_file.read_bytes() == b"part1part2"
        assert mock_provider.generate_audio.call_count == 2

    def test_creates_output_directory(self, tmp_path):
        client = TTSClient()
        mock_provider = _make_provider()
        client._provider = mock_provider

        text_file = tmp_path / "input.txt"
        text_file.write_text("Hello world.")
        output_file = tmp_path / "deep" / "nested" / "audio.mp3"

        client.generate_file(text_file, output_file, voice_id="v1")

        assert output_file.exists()

    def test_strips_markdown(self, tmp_path):
        client = TTSClient()
        mock_provider = _make_provider()
        client._provider = mock_provider

        text_file = tmp_path / "input.md"
        text_file.write_text("# Header\n\n**Bold** text here.")
        output_file = tmp_path / "audio.mp3"

        client.generate_file(text_file, output_file, voice_id="v1")

        # The text passed to generate_audio should not have markdown
        call_kwargs = mock_provider.generate_audio.call_args[1]
        assert "**" not in call_kwargs["text"]
        assert "#" not in call_kwargs["text"]


def _wav(frames: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(frames)
    return buffer.getvalue()


class TestWavOutput:
    def test_chunks_are_merged_into_one_wav(self):
        with wave.open(io.BytesIO(join_audio([_wav(b"\x01\x00" * 10), _wav(b"\x02\x00" * 5)]))) as w:
            assert w.getframerate() == 24000
            assert w.readframes(w.getnframes()) == b"\x01\x00" * 10 + b"\x02\x00" * 5

    def test_wav_is_not_saved_as_mp3(self, tmp_path):
        client = TTSClient()
        client._provider = _make_provider()
        client._provider.generate_audio.return_value = TTSResult(
            audio_data=_wav(b"\x01\x00"), mime_type="audio/wav", provider="mock", model="m",
        )
        text_file = tmp_path / "input.txt"
        text_file.write_text("Hello world.")
        result = client.generate_file(text_file, tmp_path / "audio.mp3", voice_id="v1")
        assert result == tmp_path / "audio.wav"
        assert result.exists()
        assert not (tmp_path / "audio.mp3").exists()


class TestGenerateFileChunking:
    """generate_file with a text that needs more than one request."""

    @staticmethod
    def _client(audio: list[bytes], **limits) -> TTSClient:
        client = TTSClient()
        client._provider = _make_provider(**limits)
        client._provider.generate_audio.side_effect = [
            TTSResult(audio_data=a, mime_type="", provider="mock", model="m") for a in audio
        ]
        return client

    @pytest.mark.parametrize("output_format", ["LINEAR16", "wav_24000"])
    def test_wav_chunks_become_one_valid_wav(self, tmp_path, output_format):
        client = self._client([_wav(b"\x01\x00" * 2400), _wav(b"\x02\x00" * 1200)], max_text_length=30)
        text_file = tmp_path / "input.txt"
        text_file.write_text("First paragraph here.\n\nSecond paragraph here.")
        result = client.generate_file(text_file, tmp_path / "audio.wav", voice_id="v1", output_format=output_format)
        with wave.open(str(result)) as w:
            assert w.getnframes() / w.getframerate() == pytest.approx(0.1 + 0.05)
            assert w.readframes(w.getnframes()) == b"\x01\x00" * 2400 + b"\x02\x00" * 1200

    def test_single_wav_chunk_is_written_unchanged(self, tmp_path):
        audio = _wav(b"\x01\x00" * 10) + b"LIST trailing chunk"
        text_file = tmp_path / "input.txt"
        text_file.write_text("Hello.")
        result = self._client([audio]).generate_file(
            text_file, tmp_path / "audio.wav", voice_id="v1", output_format="LINEAR16",
        )
        assert result.read_bytes() == audio

    @pytest.mark.parametrize("output_format", ["OGG_OPUS", "MULAW", "ALAW"])
    def test_unjoinable_format_fails_before_any_request(self, tmp_path, output_format):
        client = self._client([b"a", b"b"], max_text_length=30)
        text_file = tmp_path / "input.txt"
        text_file.write_text("First paragraph here.\n\nSecond paragraph here.")
        with pytest.raises(ValueError, match=f"2 chunks, and {output_format}"):
            client.generate_file(text_file, tmp_path / "audio.ogg", voice_id="v1", output_format=output_format)
        client._provider.generate_audio.assert_not_called()

    def test_unjoinable_format_is_fine_for_one_chunk(self, tmp_path):
        text_file = tmp_path / "input.txt"
        text_file.write_text("Hello.")
        result = self._client([b"OggS"]).generate_file(
            text_file, tmp_path / "audio.ogg", voice_id="v1", output_format="OGG_OPUS",
        )
        assert result.read_bytes() == b"OggS"

    def test_google_chunks_of_german_text_stay_within_4000_bytes(self, tmp_path):
        client = self._client([b"x"] * 10)
        client._provider.capabilities = get_provider("google").capabilities
        text_file = tmp_path / "input.txt"
        text_file.write_text("Über die Brücke gehen süße Mädchen täglich. " * 200, encoding="utf-8")
        client.generate_file(text_file, tmp_path / "audio.mp3", voice_id="v1")
        sizes = [len(c.kwargs["text"].encode("utf-8")) for c in client._provider.generate_audio.call_args_list]
        assert len(sizes) > 1
        assert 3900 < max(sizes) <= 4000

    def test_providers_declare_the_documented_unit(self):
        units = {n: get_provider(n).capabilities.text_length_unit for n in ("google", "elevenlabs")}
        assert units == {"google": "bytes", "elevenlabs": "characters"}
