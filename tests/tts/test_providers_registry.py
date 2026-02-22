"""Tests for tts.providers — get_provider, list_providers."""

import pytest

from tts.providers import get_provider, list_providers
from tts.providers.elevenlabs import ElevenLabsProvider
from tts.providers.google import GoogleTTSProvider


class TestListProviders:
    def test_returns_known_providers(self):
        providers = list_providers()
        assert "elevenlabs" in providers
        assert "google" in providers

    def test_returns_list(self):
        assert isinstance(list_providers(), list)


class TestGetProvider:
    def test_get_elevenlabs(self):
        p = get_provider("elevenlabs", api_key="fake-key")
        assert isinstance(p, ElevenLabsProvider)

    def test_get_google(self):
        p = get_provider("google", api_key="fake-key")
        assert isinstance(p, GoogleTTSProvider)

    def test_unknown_provider(self):
        with pytest.raises(ValueError, match="Unknown provider"):
            get_provider("azure")

    def test_api_key_passed_through(self):
        p = get_provider("elevenlabs", api_key="test-key-123")
        assert p._api_key == "test-key-123"
