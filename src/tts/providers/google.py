"""Google TTS provider: Chirp 3 HD and Gemini 2.5/3.1 via Cloud Text-to-Speech,
Gemini 3.8 and later via the Gemini API (Cloud Text-to-Speech does not offer them)."""

import base64
import os

import httpx
from google.api_core.client_options import ClientOptions
from google.cloud import texttospeech_v1 as tts

from ..model_config import ProviderModels, provider_models
from ..models import ProviderCapabilities, TTSResult, VoiceInfo
from .base import BaseTTSProvider

# Chirp 3 HD uses prefixed voice names like "en-US-Chirp3-HD-Charon"
_CHIRP3_HD_MODEL = "chirp3-hd"


def _is_gemini_model(model: str) -> bool:
    """Whether a model uses the Gemini TTS engine (short voice names,
    ``model_name`` param, prompt support). Name-based so new Gemini models added
    via model_config.yaml route correctly without a code change."""
    return model.startswith("gemini")


# Gemini models served by the Cloud Text-to-Speech API. Later ones ship on the
# Gemini API only.
_CLOUD_TTS_GEMINI_PREFIXES = ("gemini-2.5-", "gemini-3.1-")

# speechMetadata (the style field) exists in v1beta only.
_GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_GEMINI_API_TIMEOUT_S = 600.0


def _uses_gemini_api(model: str) -> bool:
    """Whether a model is called through the Gemini API instead of Cloud TTS."""
    return _is_gemini_model(model) and not model.startswith(_CLOUD_TTS_GEMINI_PREFIXES)


# Built-in fallback used when model_config.yaml has no google entry.
_BUILTIN_MODELS = ProviderModels(
    models=[
        _CHIRP3_HD_MODEL,
        "gemini-3.8-flash-tts",
        "gemini-3.8-flash-lite-tts",
        "gemini-2.5-flash-tts",
        "gemini-2.5-pro-tts",
        "gemini-2.5-flash-lite-preview-tts",
        "gemini-3.1-flash-tts-preview",
    ],
    default_model=_CHIRP3_HD_MODEL,
)

# Known Chirp 3 / Gemini voice short names
_VOICE_SHORT_NAMES = [
    "Aoede", "Charon", "Fenrir", "Kore", "Leda", "Orus", "Puck", "Zephyr",
    "Achernar", "Autonoe", "Callirrhoe", "Despina", "Erinome", "Gacrux",
    "Isonoe", "Juliet", "Keid", "Laomedeia", "Mimas", "Narvi", "Opher",
    "Proteus", "Rasalgethi", "Sadachbia", "Schedar", "Sulafat", "Umbriel",
    "Vindemiatrix", "Zubenelgenubi",
]


class GoogleTTSProvider(BaseTTSProvider):
    """TTS provider for Google's speech models.

    Through the Gemini API (API key only, WAV output only):
    - gemini-3.8-flash-tts: Current Gemini TTS; the prompt is sent as a style
    - gemini-3.8-flash-lite-tts: Cheaper variant

    Through the Cloud Text-to-Speech API:
    - chirp3-hd: High-quality neural voice (1M chars/month free tier)
    - gemini-2.5-flash-tts: Fast Gemini TTS with emotional prompt support
    - gemini-2.5-pro-tts: Highest quality Gemini TTS with emotional prompt support
    - gemini-2.5-flash-lite-preview-tts, gemini-3.1-flash-tts-preview: previews

    The Gemini models on Cloud TTS need the ``aiplatform.endpoints.predict``
    permission on the project; without it they fail with a 403.
    """

    ENV_KEYS = ["GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS"]

    def __init__(self, api_key: str | None = None):
        super().__init__(api_key)
        self._client: tts.TextToSpeechClient | None = None

    @property
    def name(self) -> str:
        return "google"

    @property
    def capabilities(self) -> ProviderCapabilities:
        cfg = provider_models(self.name, _BUILTIN_MODELS)
        return ProviderCapabilities(
            models=cfg.models,
            default_model=cfg.default_model,
            audio_formats=["MP3", "LINEAR16", "OGG_OPUS", "MULAW", "ALAW"],
            default_audio_format="MP3",
            # Gemini on Cloud TTS allows 4000 bytes, Chirp 3 HD 5000; the Gemini API documents no limit.
            max_text_length=4000,
            text_length_unit="bytes",
            supports_prosody_context=False,
            supports_voice_prompt=True,
            supports_ssml=True,
        )

    def _get_client(self) -> tts.TextToSpeechClient:
        if self._client is not None:
            return self._client

        # Try API key first (reuses existing GOOGLE_API_KEY from Gemini image gen)
        api_key = self._api_key or os.environ.get("GOOGLE_API_KEY")
        if api_key:
            client_options = ClientOptions(
                api_key=api_key,
                api_endpoint="texttospeech.googleapis.com",
            )
            self._client = tts.TextToSpeechClient(client_options=client_options)
            return self._client

        # Fall back to Application Default Credentials
        adc_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        if adc_path:
            self._client = tts.TextToSpeechClient()
            return self._client

        raise ValueError(
            "Google Cloud TTS requires authentication. "
            "Set GOOGLE_API_KEY or GOOGLE_APPLICATION_CREDENTIALS."
        )

    def _build_voice_name(self, voice_id: str, model: str, language_code: str) -> str:
        """Build the full voice name based on model type.

        Chirp 3 HD uses prefixed names: "Charon" → "en-US-Chirp3-HD-Charon"
        Gemini models use short names directly: "Charon"
        """
        if model == _CHIRP3_HD_MODEL:
            # If already prefixed, return as-is
            if "-Chirp3-HD-" in voice_id:
                return voice_id
            return f"{language_code}-Chirp3-HD-{voice_id}"
        # Gemini models use short voice names
        return voice_id

    def _audio_encoding(self, audio_format: str) -> tts.AudioEncoding:
        """Map format string to AudioEncoding enum."""
        mapping = {
            "MP3": tts.AudioEncoding.MP3,
            "LINEAR16": tts.AudioEncoding.LINEAR16,
            "OGG_OPUS": tts.AudioEncoding.OGG_OPUS,
            "MULAW": tts.AudioEncoding.MULAW,
            "ALAW": tts.AudioEncoding.ALAW,
        }
        return mapping.get(audio_format, tts.AudioEncoding.MP3)

    def _mime_type(self, audio_format: str) -> str:
        """Map format string to MIME type."""
        mapping = {
            "MP3": "audio/mpeg",
            "LINEAR16": "audio/wav",
            "OGG_OPUS": "audio/ogg",
            "MULAW": "audio/basic",
            "ALAW": "audio/basic",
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
        via_gemini_api = _uses_gemini_api(model)
        audio_format = audio_format or ("LINEAR16" if via_gemini_api else caps.default_audio_format)

        self.validate_params(model=model, audio_format=audio_format)

        if via_gemini_api:
            return self._generate_via_gemini_api(text, voice_id, model, audio_format, prompt, language_code)

        language_code = language_code or "en-US"

        # Build synthesis input — prompt only supported by Gemini models
        input_kwargs: dict = {"text": text}
        if prompt and _is_gemini_model(model):
            input_kwargs["prompt"] = prompt
        synthesis_input = tts.SynthesisInput(**input_kwargs)

        # Build voice selection
        voice_name = self._build_voice_name(voice_id, model, language_code)
        voice_kwargs: dict = {
            "language_code": language_code,
            "name": voice_name,
        }
        # Gemini models require model_name parameter
        if _is_gemini_model(model):
            voice_kwargs["model_name"] = model
        voice_params = tts.VoiceSelectionParams(**voice_kwargs)

        # Audio config
        audio_config = tts.AudioConfig(
            audio_encoding=self._audio_encoding(audio_format),
        )

        # Synthesize
        client = self._get_client()
        response = client.synthesize_speech(
            input=synthesis_input,
            voice=voice_params,
            audio_config=audio_config,
        )

        return TTSResult(
            audio_data=response.audio_content,
            mime_type=self._mime_type(audio_format),
            provider=self.name,
            model=model,
            metadata={
                "audio_format": audio_format,
                "voice_name": voice_name,
                "language_code": language_code,
                "prompt": prompt,
            },
        )

    def _generate_via_gemini_api(
        self,
        text: str,
        voice_id: str,
        model: str,
        audio_format: str,
        prompt: str | None,
        language_code: str | None,
    ) -> TTSResult:
        """Synthesize with ``generateContent``. Without a language code the model
        detects the language from the text."""
        if audio_format != "LINEAR16":
            raise ValueError(f"Model '{model}' only supports the audio format LINEAR16 (WAV), not '{audio_format}'.")
        api_key = self._api_key or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError(f"Model '{model}' uses the Gemini API, which needs an API key. Set GOOGLE_API_KEY.")

        # The text is read out verbatim, so the style must not go in there.
        part: dict = {"text": text}
        if prompt:
            part["speechMetadata"] = {"style": prompt}
        speech_config: dict = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_id}}}
        if language_code:
            speech_config["languageCode"] = language_code

        response = httpx.post(
            _GEMINI_API_URL.format(model=model),
            headers={"x-goog-api-key": api_key},
            json={
                "contents": [{"role": "user", "parts": [part]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech_config},
            },
            timeout=_GEMINI_API_TIMEOUT_S,
        )
        if response.is_error:
            raise RuntimeError(f"Gemini API error {response.status_code} for {model}: {response.text[:500]}")

        candidate = (response.json().get("candidates") or [{}])[0]
        parts = candidate.get("content", {}).get("parts", [])
        audio = b"".join(base64.b64decode(p["inlineData"]["data"]) for p in parts if "inlineData" in p)
        finish_reason = candidate.get("finishReason")
        # Anything but STOP means missing or cut-off speech.
        if not audio or finish_reason != "STOP":
            raise RuntimeError(f"{model} returned no complete audio (finish reason: {finish_reason})")

        return TTSResult(
            audio_data=audio,
            mime_type=self._mime_type(audio_format),
            provider=self.name,
            model=model,
            metadata={
                "audio_format": audio_format,
                "voice_name": voice_id,
                "language_code": language_code,
                "prompt": prompt,
            },
        )

    def list_voices(
        self,
        language_code: str | None = None,
        search: str | None = None,
    ) -> list[VoiceInfo]:
        client = self._get_client()

        request_kwargs: dict = {}
        if language_code:
            request_kwargs["language_code"] = language_code

        response = client.list_voices(**request_kwargs)

        voices = []
        for voice in response.voices:
            # Filter to Chirp3-HD and Gemini voices only
            is_chirp3 = "Chirp3-HD" in voice.name
            is_gemini = any(voice.name == short for short in _VOICE_SHORT_NAMES)
            if not is_chirp3 and not is_gemini:
                continue

            # Extract short name from prefixed Chirp3 names
            short_name = voice.name
            if is_chirp3 and "-Chirp3-HD-" in voice.name:
                short_name = voice.name.split("-Chirp3-HD-")[-1]

            # Apply search filter
            if search and search.lower() not in voice.name.lower():
                continue

            lang_codes = list(voice.language_codes)
            gender = tts.SsmlVoiceGender(voice.ssml_gender).name.lower()

            voices.append(
                VoiceInfo(
                    voice_id=short_name,
                    name=voice.name,
                    provider=self.name,
                    category="chirp3-hd" if is_chirp3 else "gemini",
                    labels={"gender": gender},
                    language_codes=lang_codes,
                )
            )

        # Deduplicate — same short name may appear multiple times for Chirp3 + Gemini
        seen: set[str] = set()
        unique: list[VoiceInfo] = []
        for v in voices:
            if v.voice_id not in seen:
                seen.add(v.voice_id)
                unique.append(v)

        return unique
