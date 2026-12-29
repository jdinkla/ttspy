"""Tests for tts.cli — command routing, exit codes."""

import argparse
from unittest.mock import MagicMock, patch

from tts import cli as tts_cli
from tts.cli import (
    generate_command,
    main,
    providers_command,
    voices_command,
)
from tts.models import TTSResult, VoiceInfo

# --- main() routing ---


class TestMainRouting:
    def test_no_command_returns_0(self):
        with patch("sys.argv", ["tts"]):
            code = main()
        assert code == 0

    @patch("tts.cli.providers_command", return_value=0)
    def test_providers_dispatched(self, mock_cmd):
        with patch("sys.argv", ["tts", "providers"]):
            code = main()
        assert code == 0
        mock_cmd.assert_called_once()


# --- providers_command ---


class TestProvidersCommand:
    @patch("tts.cli.get_provider")
    def test_lists_providers(self, mock_get, capsys):
        from tts.models import ProviderCapabilities

        mock_provider = MagicMock()
        mock_provider.capabilities = ProviderCapabilities(
            models=["m1"], default_model="m1",
            audio_formats=["mp3"], default_audio_format="mp3",
            max_text_length=5000,
            text_length_unit="characters",
            supports_prosody_context=True,
            supports_voice_prompt=False,
            supports_ssml=False,
        )
        mock_get.return_value = mock_provider

        args = argparse.Namespace(command="providers")
        code = providers_command(args)

        assert code == 0
        out = capsys.readouterr().out
        assert "m1" in out

    @patch("tts.cli.get_provider", side_effect=ValueError("no key"))
    def test_handles_missing_api_key(self, mock_get, capsys):
        args = argparse.Namespace(command="providers")
        code = providers_command(args)

        assert code == 0
        assert "not configured" in capsys.readouterr().out


# --- voices_command ---


class TestVoicesCommand:
    @patch("tts.cli.TTSClient")
    def test_lists_voices(self, mock_cls, capsys):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = [
            VoiceInfo(voice_id="v1", name="Sarah", provider="test",
                      category="premade", labels={"gender": "female"},
                      language_codes=["en-US"]),
        ]
        mock_cls.return_value = mock_client

        args = argparse.Namespace(
            provider="elevenlabs", command="voices", search=None, language=None,
        )
        code = voices_command(args)

        assert code == 0
        out = capsys.readouterr().out
        assert "Sarah" in out
        assert "1 voice(s)" in out

    @patch("tts.cli.TTSClient")
    def test_no_voices_found(self, mock_cls, capsys):
        mock_client = MagicMock()
        mock_client.list_voices.return_value = []
        mock_cls.return_value = mock_client

        args = argparse.Namespace(
            provider="elevenlabs", command="voices", search=None, language=None,
        )
        code = voices_command(args)

        assert code == 0
        assert "No voices found" in capsys.readouterr().out

    @patch("tts.cli.TTSClient", side_effect=ValueError("no key"))
    def test_error_returns_1(self, mock_cls, capsys):
        args = argparse.Namespace(
            provider="elevenlabs", command="voices", search=None, language=None,
        )
        code = voices_command(args)

        assert code == 1


# --- test_command ---


class TestTestCommand:
    @patch("tts.cli.TTSClient")
    def test_generates_audio(self, mock_cls, tmp_path, capsys):
        mock_client = MagicMock()
        mock_client.generate_audio.return_value = TTSResult(
            audio_data=b"test-audio", mime_type="audio/mpeg",
            provider="test", model="m",
        )
        mock_cls.return_value = mock_client

        output = tmp_path / "test.mp3"
        args = argparse.Namespace(
            provider="elevenlabs", command="test",
            voice_id="v1", text="Hello", output=str(output),
            model=None, prompt=None, language=None,
        )
        code = tts_cli.test_command(args)

        assert code == 0
        assert output.exists()
        assert output.read_bytes() == b"test-audio"

    @patch("tts.cli.TTSClient", side_effect=ValueError("no key"))
    def test_error_returns_1(self, mock_cls, capsys):
        args = argparse.Namespace(
            provider="elevenlabs", command="test",
            voice_id="v1", text="Hi", output="test.mp3",
            model=None, prompt=None, language=None,
        )
        code = tts_cli.test_command(args)
        assert code == 1


# --- generate_command ---


class TestGenerateCommand:
    @patch("tts.cli.TTSClient")
    def test_generates_file(self, mock_cls, tmp_path, capsys):
        mock_client = MagicMock()
        mock_client.generate_file.return_value = tmp_path / "out" / "audio.mp3"
        mock_cls.return_value = mock_client

        text_file = tmp_path / "input.md"
        text_file.write_text("Hello world.")

        args = argparse.Namespace(
            provider="elevenlabs", command="generate",
            text_file=str(text_file), output_dir=str(tmp_path / "out"),
            voice="v1", model=None, filename="audio.mp3",
            prompt=None, language=None,
        )
        code = generate_command(args)

        assert code == 0
        mock_client.generate_file.assert_called_once()

    def test_missing_file_returns_1(self, tmp_path, capsys):
        args = argparse.Namespace(
            provider="elevenlabs", command="generate",
            text_file=str(tmp_path / "nope.md"), output_dir=str(tmp_path),
            voice="v1", model=None, filename="audio.mp3",
            prompt=None, language=None,
        )
        code = generate_command(args)

        assert code == 1
        assert "not found" in capsys.readouterr().err

    @patch("tts.cli.TTSClient", side_effect=ValueError("no key"))
    def test_error_returns_1(self, mock_cls, tmp_path, capsys):
        text_file = tmp_path / "input.md"
        text_file.write_text("Hello.")

        args = argparse.Namespace(
            provider="elevenlabs", command="generate",
            text_file=str(text_file), output_dir=str(tmp_path),
            voice="v1", model=None, filename="audio.mp3",
            prompt=None, language=None,
        )
        code = generate_command(args)

        assert code == 1
