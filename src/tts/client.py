"""Provider-agnostic TTS client."""

import io
import json
import threading
import time
import wave
from datetime import UTC, datetime
from pathlib import Path

from .models import TTSResult
from .providers import get_provider
from .providers.base import BaseTTSProvider
from .text_utils import normalize_for_speech, split_text_into_chunks, strip_markdown

_log_lock = threading.Lock()

# Formats whose chunks join_audio can put into one file, by the start of their name.
_JOINABLE_FORMATS = ("mp3", "wav", "linear16", "pcm")


def audio_path_for(path: Path, audio: bytes) -> Path:
    """Return ``path``, with ``.mp3`` replaced by ``.wav`` when the audio is WAV."""
    if audio.startswith(b"RIFF") and path.suffix.lower() == ".mp3":
        return path.with_suffix(".wav")
    return path


def join_audio(parts: list[bytes]) -> bytes:
    """Join chunks into one file. WAV chunks each have a header, so they are
    merged. MP3 and raw PCM are simply appended."""
    if len(parts) < 2 or not all(p.startswith(b"RIFF") for p in parts):
        return b"".join(parts)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        for i, part in enumerate(parts):
            with wave.open(io.BytesIO(part), "rb") as chunk:
                if i == 0:
                    out.setnchannels(chunk.getnchannels())
                    out.setsampwidth(chunk.getsampwidth())
                    out.setframerate(chunk.getframerate())
                out.writeframes(chunk.readframes(chunk.getnframes()))
    return buffer.getvalue()


class TTSClient:
    """High-level client for text-to-speech generation.

    Delegates to provider-specific implementations (ElevenLabs, Google Cloud TTS).
    """

    def __init__(
        self,
        provider: str = "elevenlabs",
        api_key: str | None = None,
        usage_log: Path | None = None,
    ):
        """Initialize the TTS client.

        Args:
            provider: Provider name (elevenlabs, google).
            api_key: API key. Falls back to provider-specific env vars.
            usage_log: Path to a JSONL file for logging usage.
                       Pass None to disable logging.
        """
        self._provider_name = provider
        self._api_key = api_key
        self._provider: BaseTTSProvider | None = None
        self.usage_log = usage_log

    @property
    def provider_name(self) -> str:
        return self._provider_name

    def _get_provider(self) -> BaseTTSProvider:
        if self._provider is None:
            self._provider = get_provider(self._provider_name, api_key=self._api_key)
        return self._provider

    def list_voices(
        self,
        search: str | None = None,
        language_code: str | None = None,
    ) -> list:
        """List available voices from the provider."""
        provider = self._get_provider()
        return provider.list_voices(language_code=language_code, search=search)

    def generate_audio(
        self,
        text: str,
        voice_id: str,
        model_id: str | None = None,
        output_format: str | None = None,
        previous_text: str | None = None,
        next_text: str | None = None,
        prompt: str | None = None,
        language_code: str | None = None,
        speed: float | None = None,
    ) -> TTSResult:
        """Generate speech audio from text.

        Args:
            text: Text to convert to speech.
            voice_id: Voice ID to use.
            model_id: Model identifier. None = provider default.
            output_format: Audio output format. None = provider default.
            previous_text: Text before this chunk for prosody continuity.
            next_text: Text after this chunk for prosody continuity.
            prompt: Emotional/style prompt (Gemini models).
            language_code: BCP-47 language code (Google only).
            speed: Speaking rate, 1.0 = normal (ElevenLabs only: 0.7 to 1.2). None = the voice's own.

        Returns:
            TTSResult with audio data and metadata.

        Raises:
            ValueError: If ``speed`` is set and the provider has no such setting.
        """
        provider = self._get_provider()
        caps = provider.capabilities

        kwargs: dict = {
            "text": text,
            "voice_id": voice_id,
            "model": model_id,
            "audio_format": output_format,
        }

        if caps.supports_prosody_context:
            kwargs["previous_text"] = previous_text
            kwargs["next_text"] = next_text

        if caps.supports_voice_prompt and prompt:
            kwargs["prompt"] = prompt

        if language_code:
            kwargs["language_code"] = language_code

        if speed is not None:
            if not caps.supports_speed:
                raise ValueError(f"{self._provider_name} has no speed setting")
            kwargs["speed"] = speed

        t0 = time.monotonic()
        result = provider.generate_audio(**kwargs)
        self._log_usage(result, text, voice_id, time.monotonic() - t0)
        return result

    def _log_usage(
        self, result: TTSResult, text: str, voice_id: str, duration_s: float,
    ) -> None:
        """Log a TTS API call to the usage JSONL file."""
        if self.usage_log is None:
            return

        entry: dict = {
            "timestamp": datetime.now(UTC).isoformat(),
            "provider": result.provider,
            "model": result.model,
            "method": "generate_audio",
            "task": "tts",
            "duration_s": round(duration_s, 3),
            "text_bytes": len(text.encode("utf-8")),
            "voice_id": voice_id,
        }
        entry.update(result.metadata)
        line = json.dumps(entry, default=str) + "\n"
        with _log_lock, open(self.usage_log, "a", encoding="utf-8") as f:
            f.write(line)

    def generate_file(
        self,
        text_path: str | Path,
        output_path: str | Path,
        voice_id: str,
        model_id: str | None = None,
        output_format: str | None = None,
        prompt: str | None = None,
        language_code: str | None = None,
    ) -> Path:
        """Generate speech from a text file, handling chunking and stitching.

        Args:
            text_path: Path to the input text file (.md or .txt).
            output_path: Path for the output audio file. If the model returns
                WAV, a ``.mp3`` suffix becomes ``.wav``.
            voice_id: Voice ID to use.
            model_id: Model identifier. None = provider default.
            output_format: Audio output format. None = provider default.
            prompt: Emotional/style prompt (Gemini models).
            language_code: BCP-47 language code (Google only).

        Returns:
            Path to the generated audio file.

        Raises:
            ValueError: If the text needs several chunks and ``output_format``
                can't be joined (OGG_OPUS, MULAW, ALAW).
        """
        text_path = Path(text_path)
        output_path = Path(output_path)

        provider = self._get_provider()
        caps = provider.capabilities

        # Read and preprocess text
        raw_text = text_path.read_text(encoding="utf-8")
        clean_text = strip_markdown(raw_text)
        clean_text = normalize_for_speech(clean_text)
        chunks = split_text_into_chunks(clean_text, max_length=caps.max_text_length, unit=caps.text_length_unit)

        if len(chunks) > 1 and output_format and not output_format.lower().startswith(_JOINABLE_FORMATS):
            raise ValueError(
                f"The text needs {len(chunks)} chunks, and {output_format} audio can't be joined into one file. "
                "Use MP3 or WAV."
            )

        print(f"Processing {len(chunks)} chunk(s)...")

        # Generate audio for each chunk
        audio_parts: list[bytes] = []

        for i, chunk in enumerate(chunks):
            print(f"  Generating chunk {i + 1}/{len(chunks)} ({len(chunk)} chars)...")
            previous_text = chunks[i - 1] if i > 0 else None
            next_text = chunks[i + 1] if i < len(chunks) - 1 else None
            result = self.generate_audio(
                text=chunk,
                voice_id=voice_id,
                model_id=model_id,
                output_format=output_format,
                previous_text=previous_text,
                next_text=next_text,
                prompt=prompt,
                language_code=language_code,
            )
            audio_parts.append(result.audio_data)

        # Concatenate audio chunks
        audio = join_audio(audio_parts)
        output_path = audio_path_for(output_path, audio)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(audio)

        print(f"Audio saved to: {output_path}")
        return output_path
