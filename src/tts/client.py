"""Provider-agnostic TTS client."""

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

_log_lock = threading.Lock()

from .models import TTSResult
from .providers import get_provider
from .providers.base import BaseTTSProvider
from .text_utils import normalize_for_speech, split_text_into_chunks, strip_markdown


class TTSClient:
    """High-level client for text-to-speech generation.

    Delegates to provider-specific implementations (ElevenLabs, Google Cloud TTS, OpenAI).
    """

    def __init__(
        self,
        provider: str = "elevenlabs",
        api_key: str | None = None,
        usage_log: Path | None = None,
    ):
        """Initialize the TTS client.

        Args:
            provider: Provider name (elevenlabs, google, openai).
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
    ) -> TTSResult:
        """Generate speech audio from text.

        Args:
            text: Text to convert to speech.
            voice_id: Voice ID to use.
            model_id: Model identifier. None = provider default.
            output_format: Audio output format. None = provider default.
            previous_text: Text before this chunk for prosody continuity.
            next_text: Text after this chunk for prosody continuity.
            prompt: Emotional/style prompt (Gemini and OpenAI gpt-* models).
            language_code: BCP-47 language code (Google only).

        Returns:
            TTSResult with audio data and metadata.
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
            "timestamp": datetime.now(timezone.utc).isoformat(),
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
        with _log_lock:
            with open(self.usage_log, "a", encoding="utf-8") as f:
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
            output_path: Path for the output audio file.
            voice_id: Voice ID to use.
            model_id: Model identifier. None = provider default.
            output_format: Audio output format. None = provider default.
            prompt: Emotional/style prompt (Gemini and OpenAI gpt-* models).
            language_code: BCP-47 language code (Google only).

        Returns:
            Path to the generated audio file.
        """
        text_path = Path(text_path)
        output_path = Path(output_path)

        provider = self._get_provider()
        max_chars = provider.capabilities.max_text_bytes

        # Read and preprocess text
        raw_text = text_path.read_text(encoding="utf-8")
        clean_text = strip_markdown(raw_text)
        clean_text = normalize_for_speech(clean_text)
        chunks = split_text_into_chunks(clean_text, max_chars=max_chars)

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
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "wb") as f:
            for part in audio_parts:
                f.write(part)

        print(f"Audio saved to: {output_path}")
        return output_path
