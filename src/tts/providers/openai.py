"""OpenAI TTS provider (gpt-4o-mini-tts + legacy tts-1 models)."""

from openai import OpenAI

from ..model_config import ProviderModels, provider_models
from ..models import ProviderCapabilities, TTSResult, VoiceInfo
from .base import BaseTTSProvider

# Built-in fallback used when model_config.yaml has no openai entry.
_BUILTIN_MODELS = ProviderModels(
    models=["gpt-4o-mini-tts", "tts-1-hd", "tts-1"],
    default_model="gpt-4o-mini-tts",
)

# Voices documented by OpenAI's TTS API. Hardcoded because OpenAI exposes no
# voice-list endpoint; superset of the Literal in
# openai.types.audio.speech_create_params (fable/nova/onyx are documented and
# accepted by the API but absent from the SDK Literal, which also allows str).
_VOICES = [
    "alloy",
    "ash",
    "ballad",
    "coral",
    "echo",
    "fable",
    "nova",
    "onyx",
    "sage",
    "shimmer",
    "verse",
    "marin",
    "cedar",
]

# Substring used to recognize TTS-capable models when filtering /v1/models.
_TTS_MODEL_PATTERN = "tts"


def _supports_instructions(model: str) -> bool:
    """Whether a model accepts the ``instructions`` steering parameter.

    Name-based (``gpt-*``, e.g. gpt-4o-mini-tts and its dated snapshots) so
    models added via model_config.yaml keep their prompt; the legacy
    tts-1/tts-1-hd models ignore instructions.
    """
    return model.startswith("gpt-")


class OpenAIProvider(BaseTTSProvider):
    """TTS provider using OpenAI's audio.speech API.

    Supports:
    - gpt-4o-mini-tts: Steerable via natural-language instructions, cheap.
    - tts-1-hd: Higher fidelity legacy model.
    - tts-1: Lowest-latency legacy model.
    """

    ENV_KEYS = ["OPENAI_API_KEY"]

    def __init__(self, api_key: str | None = None):
        super().__init__(api_key)
        self._client: OpenAI | None = None

    @property
    def name(self) -> str:
        return "openai"

    @property
    def capabilities(self) -> ProviderCapabilities:
        cfg = provider_models(self.name, _BUILTIN_MODELS)
        return ProviderCapabilities(
            models=cfg.models,
            default_model=cfg.default_model,
            audio_formats=["mp3", "opus", "aac", "flac", "wav", "pcm"],
            default_audio_format="mp3",
            max_text_bytes=4096,
            supports_prosody_context=False,
            supports_voice_prompt=True,
            supports_ssml=False,
        )

    def _get_client(self) -> OpenAI:
        if self._client is None:
            api_key = self._get_api_key(self.ENV_KEYS)
            self._client = OpenAI(api_key=api_key)
        return self._client

    def _mime_type(self, audio_format: str) -> str:
        mapping = {
            "mp3": "audio/mpeg",
            "opus": "audio/ogg",
            "aac": "audio/aac",
            "flac": "audio/flac",
            "wav": "audio/wav",
            "pcm": "audio/L16",
        }
        return mapping.get(audio_format, "audio/mpeg")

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
    ) -> TTSResult:
        caps = self.capabilities
        model = model or caps.default_model
        audio_format = audio_format or caps.default_audio_format

        self.validate_params(model=model, audio_format=audio_format)

        kwargs: dict = {
            "model": model,
            "voice": voice_id,
            "input": text,
            "response_format": audio_format,
        }
        instructions = prompt if prompt and _supports_instructions(model) else None
        if instructions:
            kwargs["instructions"] = instructions

        client = self._get_client()
        response = client.audio.speech.create(**kwargs)
        audio_bytes = response.content

        return TTSResult(
            audio_data=audio_bytes,
            mime_type=self._mime_type(audio_format),
            provider=self.name,
            model=model,
            metadata={
                "audio_format": audio_format,
                "voice": voice_id,
                "instructions": instructions,
            },
        )

    def list_voices(
        self,
        language_code: str | None = None,
        search: str | None = None,
    ) -> list[VoiceInfo]:
        voices: list[VoiceInfo] = []
        for v in _VOICES:
            if search and search.lower() not in v.lower():
                continue
            voices.append(
                VoiceInfo(
                    voice_id=v,
                    name=v.capitalize(),
                    provider=self.name,
                    category="premade",
                    labels={},
                )
            )
        return voices

    def list_models(self) -> list[str] | None:
        client = self._get_client()
        response = client.models.list()
        models = response.data if hasattr(response, "data") else list(response)
        return [m.id for m in models if _TTS_MODEL_PATTERN in m.id]
