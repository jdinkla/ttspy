"""ElevenLabs TTS provider."""

from elevenlabs.client import ElevenLabs

from ..model_config import ProviderModels, provider_models
from ..models import ProviderCapabilities, TTSResult, VoiceInfo
from .base import BaseTTSProvider

# Built-in fallback used when model_config.yaml has no elevenlabs entry.
_BUILTIN_MODELS = ProviderModels(
    models=[
        "eleven_v4",
        "eleven_v3",
        "eleven_multilingual_v2",
        "eleven_flash_v2_5",
        "eleven_flash_v2",
    ],
    default_model="eleven_v4",
)


class ElevenLabsProvider(BaseTTSProvider):
    """TTS provider using ElevenLabs API."""

    ENV_KEYS = ["ELEVENLABS_API_KEY"]

    def __init__(self, api_key: str | None = None):
        super().__init__(api_key)
        self._client: ElevenLabs | None = None

    @property
    def name(self) -> str:
        return "elevenlabs"

    @property
    def capabilities(self) -> ProviderCapabilities:
        cfg = provider_models(self.name, _BUILTIN_MODELS)
        return ProviderCapabilities(
            models=cfg.models,
            default_model=cfg.default_model,
            audio_formats=[
                "mp3_44100_128", "mp3_22050_32", "pcm_16000", "pcm_22050",
                "wav_16000", "wav_22050", "wav_24000", "wav_44100", "wav_48000",
            ],
            default_audio_format="mp3_44100_128",
            # The limit of eleven_v3; the other models allow more.
            max_text_length=5000,
            text_length_unit="characters",
            supports_prosody_context=True,
            supports_voice_prompt=False,
            supports_ssml=False,
            supports_speed=True,
        )

    def _get_client(self) -> ElevenLabs:
        if self._client is None:
            api_key = self._get_api_key(self.ENV_KEYS)
            self._client = ElevenLabs(api_key=api_key)
        return self._client

    def generate_audio(
        self,
        text: str,
        voice_id: str,
        model: str | None = None,
        audio_format: str | None = None,
        prompt: str | None = None,
        previous_text: str | None = None,
        next_text: str | None = None,
        language_code: str | None = None,
        speed: float | None = None,
    ) -> TTSResult:
        caps = self.capabilities
        model = model or caps.default_model
        audio_format = audio_format or caps.default_audio_format

        self.validate_params(model=model, audio_format=audio_format)

        kwargs: dict = {
            "voice_id": voice_id,
            "text": text,
            "model_id": model,
            "output_format": audio_format,
        }
        if previous_text:
            kwargs["previous_text"] = previous_text
        if next_text:
            kwargs["next_text"] = next_text

        client = self._get_client()
        if speed is not None:
            # voice_settings replaces the voice's own settings, so send those along
            own = client.voices.settings.get(voice_id)
            kwargs["voice_settings"] = own.model_copy(update={"speed": speed})
        audio_iterator = client.text_to_speech.convert(**kwargs)
        audio_bytes = b"".join(audio_iterator)

        return TTSResult(
            audio_data=audio_bytes,
            mime_type=_mime_type(audio_format),
            provider=self.name,
            model=model,
            metadata={"audio_format": audio_format},
        )

    def list_models(self) -> list[str] | None:
        client = self._get_client()
        models = client.models.list()
        return [m.model_id for m in models if m.can_do_text_to_speech]

    def list_voices(
        self,
        language_code: str | None = None,
        search: str | None = None,
    ) -> list[VoiceInfo]:
        client = self._get_client()

        if search:
            response = client.voices.search(search=search, page_size=100)
        else:
            response = client.voices.search(page_size=100)

        voices = []
        for v in response.voices:
            voices.append(
                VoiceInfo(
                    voice_id=v.voice_id,
                    name=v.name,
                    provider=self.name,
                    category=v.category,
                    labels=v.labels or {},
                )
            )
        return voices


def _mime_type(audio_format: str) -> str:
    """MIME type for an ElevenLabs output format such as ``mp3_44100_128`` or ``wav_44100``."""
    return {"wav": "audio/wav", "pcm": "audio/pcm"}.get(audio_format.split("_")[0], "audio/mpeg")
