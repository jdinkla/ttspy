"""Tests for tts.models — VoiceInfo, TTSResult, ProviderCapabilities."""

from tts.models import TTSResult, VoiceInfo


class TestVoiceInfo:
    def test_required_fields(self):
        v = VoiceInfo(voice_id="id1", name="Voice One")
        assert v.voice_id == "id1"
        assert v.name == "Voice One"

    def test_defaults(self):
        v = VoiceInfo(voice_id="id1", name="Voice")
        assert v.provider == ""
        assert v.category is None
        assert v.labels == {}
        assert v.language_codes == []

    def test_full_construction(self, sample_voice):
        assert sample_voice.voice_id == "abc123"
        assert sample_voice.labels["gender"] == "female"
        assert "en-US" in sample_voice.language_codes

    def test_serialization_round_trip(self, sample_voice):
        data = sample_voice.model_dump()
        restored = VoiceInfo(**data)
        assert restored == sample_voice


class TestTTSResult:
    def test_construction(self, sample_tts_result):
        assert isinstance(sample_tts_result.audio_data, bytes)
        assert sample_tts_result.mime_type == "audio/mpeg"
        assert sample_tts_result.provider == "test"

    def test_metadata_default(self):
        r = TTSResult(audio_data=b"data", mime_type="audio/wav", provider="p", model="m")
        assert r.metadata == {}


class TestProviderCapabilities:
    def test_elevenlabs_caps(self, elevenlabs_capabilities):
        caps = elevenlabs_capabilities
        assert "eleven_multilingual_v2" in caps.models
        assert caps.supports_prosody_context is True
        assert caps.supports_voice_prompt is False

    def test_google_caps(self, google_capabilities):
        caps = google_capabilities
        assert "chirp3-hd" in caps.models
        assert caps.supports_voice_prompt is True
        assert caps.supports_prosody_context is False
        assert (caps.max_text_length, caps.text_length_unit) == (4000, "bytes")
