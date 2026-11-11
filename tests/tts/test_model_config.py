"""Tests for tts.model_config — YAML-driven model lists with built-in fallback."""

import textwrap

import pytest

from tts import model_config
from tts.model_config import ProviderModels, provider_models, reset_cache
from tts.providers.elevenlabs import ElevenLabsProvider
from tts.providers.google import GoogleTTSProvider
from tts.providers.openai import OpenAIProvider

_FALLBACK = ProviderModels(models=["built-in"], default_model="built-in")


@pytest.fixture(autouse=True)
def _clean_cache():
    """Config is cached per path; clear it around every test."""
    reset_cache()
    yield
    reset_cache()


def _write_config(tmp_path, body: str):
    path = tmp_path / "model_config.yaml"
    path.write_text(textwrap.dedent(body))
    return path


class TestProviderModels:
    def test_reads_from_config(self, tmp_path, monkeypatch):
        cfg = _write_config(
            tmp_path,
            """
            providers:
              openai:
                default_model: new-default
                models: [new-default, extra]
            """,
        )
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        result = provider_models("openai", _FALLBACK)
        assert result.models == ["new-default", "extra"]
        assert result.default_model == "new-default"

    def test_missing_provider_falls_back(self, tmp_path, monkeypatch):
        cfg = _write_config(tmp_path, "providers:\n  google: {}\n")
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        result = provider_models("openai", _FALLBACK)
        assert result == _FALLBACK

    def test_partial_entry_fills_missing_key_from_fallback(self, tmp_path, monkeypatch):
        cfg = _write_config(
            tmp_path,
            "providers:\n  openai:\n    models: [only-list]\n",
        )
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        result = provider_models("openai", _FALLBACK)
        assert result.models == ["only-list"]
        assert result.default_model == "built-in"  # from fallback

    def test_missing_file_falls_back(self, tmp_path, monkeypatch):
        monkeypatch.setenv(model_config.ENV_VAR, str(tmp_path / "nope.yaml"))
        assert provider_models("openai", _FALLBACK) == _FALLBACK

    def test_malformed_yaml_falls_back(self, tmp_path, monkeypatch):
        cfg = _write_config(tmp_path, "providers: [not, a, mapping\n")
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))
        assert provider_models("openai", _FALLBACK) == _FALLBACK


class TestPackagedDefaults:
    """With no override, providers get their packaged model_config.yaml values,
    which match the historical hardcoded lists."""

    def test_openai(self):
        caps = OpenAIProvider(api_key="k").capabilities
        assert caps.default_model == "gpt-4o-mini-tts"
        assert caps.models == ["gpt-4o-mini-tts", "tts-1-hd", "tts-1"]

    def test_elevenlabs(self):
        caps = ElevenLabsProvider(api_key="k").capabilities
        assert caps.default_model == "eleven_multilingual_v2"
        assert "eleven_v3" in caps.models

    def test_google(self):
        caps = GoogleTTSProvider(api_key="k").capabilities
        assert caps.default_model == "chirp3-hd"
        assert "gemini-2.5-flash-tts" in caps.models


class TestConfigDrivenCapabilities:
    def test_override_reaches_provider(self, tmp_path, monkeypatch):
        cfg = _write_config(
            tmp_path,
            """
            providers:
              openai:
                default_model: gpt-5-tts
                models: [gpt-5-tts, gpt-4o-mini-tts]
            """,
        )
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        caps = OpenAIProvider(api_key="k").capabilities
        assert caps.default_model == "gpt-5-tts"
        assert caps.models == ["gpt-5-tts", "gpt-4o-mini-tts"]

    def test_config_added_gemini_model_routes_as_gemini(self, tmp_path, monkeypatch):
        """A newly configured gemini-* model must route through the Gemini
        engine (short voice names + model_name) via name-based detection."""
        from tts.providers.google import _is_gemini_model

        assert _is_gemini_model("gemini-9.9-flash-tts")
        assert not _is_gemini_model("chirp3-hd")

    def test_config_added_openai_snapshot_keeps_instructions(self, tmp_path, monkeypatch):
        """A configured gpt-* snapshot must still receive the prompt as
        ``instructions`` (name-based, not an exact-match on gpt-4o-mini-tts)."""
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        cfg = _write_config(
            tmp_path,
            """
            providers:
              openai:
                models: [gpt-4o-mini-tts-2025-12-15, tts-1]
            """,
        )
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))
        provider = OpenAIProvider(api_key="k")
        provider._client = MagicMock()
        provider._client.audio.speech.create.return_value = SimpleNamespace(content=b"a")

        result = provider.generate_audio(
            text="Hi", voice_id="alloy", model="gpt-4o-mini-tts-2025-12-15", prompt="Calm",
        )

        assert provider._client.audio.speech.create.call_args[1]["instructions"] == "Calm"
        assert result.metadata["instructions"] == "Calm"
