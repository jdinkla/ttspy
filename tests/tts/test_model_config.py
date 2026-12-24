"""Tests for tts.model_config — YAML-driven model lists with built-in fallback."""

import textwrap

import pytest

from tts import model_config
from tts.model_config import ProviderModels, provider_models, reset_cache
from tts.providers.elevenlabs import ElevenLabsProvider
from tts.providers.google import GoogleTTSProvider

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
              elevenlabs:
                default_model: new-default
                models: [new-default, extra]
            """,
        )
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        result = provider_models("elevenlabs", _FALLBACK)
        assert result.models == ["new-default", "extra"]
        assert result.default_model == "new-default"

    def test_missing_provider_falls_back(self, tmp_path, monkeypatch):
        cfg = _write_config(tmp_path, "providers:\n  google: {}\n")
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        result = provider_models("elevenlabs", _FALLBACK)
        assert result == _FALLBACK

    def test_partial_entry_fills_missing_key_from_fallback(self, tmp_path, monkeypatch):
        cfg = _write_config(
            tmp_path,
            "providers:\n  elevenlabs:\n    models: [only-list]\n",
        )
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        result = provider_models("elevenlabs", _FALLBACK)
        assert result.models == ["only-list"]
        assert result.default_model == "built-in"  # from fallback

    def test_missing_file_falls_back(self, tmp_path, monkeypatch):
        monkeypatch.setenv(model_config.ENV_VAR, str(tmp_path / "nope.yaml"))
        assert provider_models("elevenlabs", _FALLBACK) == _FALLBACK

    def test_malformed_yaml_falls_back(self, tmp_path, monkeypatch):
        cfg = _write_config(tmp_path, "providers: [not, a, mapping\n")
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))
        assert provider_models("elevenlabs", _FALLBACK) == _FALLBACK


class TestPackagedDefaults:
    """With no override, providers get their packaged model_config.yaml values,
    which match the historical hardcoded lists."""

    def test_elevenlabs(self):
        caps = ElevenLabsProvider(api_key="k").capabilities
        assert caps.default_model == "eleven_v4"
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
              elevenlabs:
                default_model: eleven_v9
                models: [eleven_v9, eleven_v4]
            """,
        )
        monkeypatch.setenv(model_config.ENV_VAR, str(cfg))

        caps = ElevenLabsProvider(api_key="k").capabilities
        assert caps.default_model == "eleven_v9"
        assert caps.models == ["eleven_v9", "eleven_v4"]

    def test_config_added_gemini_model_routes_as_gemini(self, tmp_path, monkeypatch):
        """A newly configured gemini-* model must route through the Gemini
        engine (short voice names + model_name) via name-based detection."""
        from tts.providers.google import _is_gemini_model

        assert _is_gemini_model("gemini-9.9-flash-tts")
        assert not _is_gemini_model("chirp3-hd")
