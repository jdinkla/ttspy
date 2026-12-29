"""Synthesize an ordered script into one WAV track with per-line timing.

Each line is synthesized on its own, so its duration is measured, not
estimated. Lines are sent with their neighbours as prosody context (used by
providers that support it, e.g. ElevenLabs).

Segments are cached in ``segments_dir`` as ``<nn>-<label>-<hash>.wav``. The
hash covers what decides the audio (provider, model, voice, text, prompt, and
the output format, language and speed when they are not the defaults), so
editing one line re-synthesizes only that line, and a fully cached run makes no API
calls. An older take of a line is removed only when the new one has arrived.
Neighbour text is sent but not hashed: editing a line does not
re-synthesize the lines around it.

Leading and trailing silence is trimmed from each segment (``SilenceTrim``),
so a line's ``pause_after_s`` is the gap you actually hear.

Timing and trimming need PCM, so the output format must produce WAV:
Google ``LINEAR16``, ElevenLabs ``wav_24000`` (``wav_44100``
and up need ElevenLabs' Pro tier).
"""

from __future__ import annotations

import array
import glob
import hashlib
import json
import re
import wave
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .client import TTSClient


@dataclass(frozen=True)
class ScriptLine:
    """One line of a script."""

    text: str
    voice_id: str | None = None  # None = the script's voice
    prompt: str | None = None  # delivery hint (providers with voice prompts)
    pause_after_s: float = 0.0
    label: str = "line"  # names the segment file, e.g. a cue id or speaker


@dataclass(frozen=True)
class SilenceTrim:
    """How leading/trailing silence is cut from each segment (16-bit PCM only)."""

    threshold_dbfs: float = -45.2  # samples at or below this level count as silence (180 in 16-bit)
    margin_s: float = 0.04  # kept around speech so word edges are not clipped

    @property
    def threshold(self) -> int:
        """The threshold as a 16-bit sample amplitude."""
        return round(32768 * 10 ** (self.threshold_dbfs / 20))


@dataclass(frozen=True)
class LineTiming:
    """Where a line landed in the track."""

    index: int
    label: str
    start_s: float  # in the track
    duration_s: float  # speech after trimming, without the pause
    trimmed_start_s: float  # seconds cut from the segment's start (to map segment times into the track)
    segment: Path
    cached: bool


@dataclass(frozen=True)
class TimedTrack:
    path: Path
    lines: list[LineTiming]
    total_s: float  # including the last line's pause


def synthesize_script(
    client: TTSClient,
    lines: Sequence[ScriptLine],
    *,
    voice_id: str,
    segments_dir: Path,
    output_path: Path,
    model_id: str | None = None,
    output_format: str = "wav",
    language_code: str | None = None,
    speed: float | None = None,
    trim: SilenceTrim | None = SilenceTrim(),
    force: bool = False,
    on_line: Callable[[ScriptLine, LineTiming], None] | None = None,
) -> TimedTrack:
    """Synthesize ``lines`` into one WAV at ``output_path`` and return its timing.

    Args:
        client: The TTS client (its provider is part of the cache key).
        lines: The script, in order.
        voice_id: Voice for lines that don't set their own.
        segments_dir: Where per-line segments are cached.
        output_path: The WAV track to write.
        model_id: Model identifier. None = provider default.
        output_format: A provider format that produces WAV.
        language_code: BCP-47 language code (Google only).
        speed: Speaking rate, 1.0 = normal (ElevenLabs only). None = the voice's own.
        trim: Silence trimming; None keeps segments as synthesized.
        force: Re-synthesize every line, ignoring the cache.
        on_line: Called after each line, e.g. for progress output.

    Raises:
        ValueError: On an empty script, a segment that is not WAV, segments
            whose formats differ, or trimming a segment that is not 16-bit.
    """
    if not lines:
        raise ValueError("The script has no lines")
    segments_dir.mkdir(parents=True, exist_ok=True)
    width = max(2, len(str(len(lines) - 1)))

    params: wave._wave_params | None = None
    audio: list[bytes] = []
    timings: list[LineTiming] = []
    cursor = 0.0
    for i, line in enumerate(lines):
        voice = line.voice_id or voice_id
        key = _segment_key(client.provider_name, model_id, voice, line, output_format, language_code, speed)
        prefix = f"{i:0{width}d}-{_safe_label(line.label)}-"
        segment = segments_dir / f"{prefix}{key}.wav"

        cached = segment.exists() and not force
        if not cached:
            result = client.generate_audio(
                text=line.text,
                voice_id=voice,
                model_id=model_id,
                output_format=output_format,
                previous_text=lines[i - 1].text if i > 0 else None,
                next_text=lines[i + 1].text if i + 1 < len(lines) else None,
                prompt=line.prompt,
                language_code=language_code,
                **({} if speed is None else {"speed": speed}),
            )
            if not result.audio_data.startswith(b"RIFF"):
                raise ValueError(
                    f"Line {i} ({line.label}): output format {output_format!r} did not produce WAV; "
                    "use e.g. 'LINEAR16' (Google) or 'wav_24000' (ElevenLabs)"
                )
            _store_segment(segment, prefix, result.audio_data)

        seg_params, data = _read_wav(segment)
        if params is None:
            params = seg_params
        elif seg_params[:3] != params[:3]:
            raise ValueError(
                f"{segment.name}: format (channels, sample width, rate) {tuple(seg_params[:3])} "
                f"differs from {tuple(params[:3])}"
            )
        cut = 0.0
        if trim is not None:
            data, cut = _trim_silence(seg_params, data, trim, segment)

        bytes_per_frame = params.nchannels * params.sampwidth
        duration = len(data) / bytes_per_frame / params.framerate
        silence = b"\x80" if params.sampwidth == 1 else b"\0"  # 8-bit PCM is unsigned
        audio += [data, silence * (round(line.pause_after_s * params.framerate) * bytes_per_frame)]
        timing = LineTiming(i, line.label, cursor, duration, cut, segment, cached)
        timings.append(timing)
        if on_line:
            on_line(line, timing)
        cursor += duration + line.pause_after_s

    assert params is not None
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as out:
        out.setnchannels(params.nchannels)
        out.setsampwidth(params.sampwidth)
        out.setframerate(params.framerate)
        out.writeframes(b"".join(audio))
    return TimedTrack(output_path, timings, cursor)


def _store_segment(segment: Path, prefix: str, audio: bytes) -> None:
    """Store a new take, then remove the line's older ones and the files derived from them.

    In that order: a take is paid for and can't be repeated, so a failed request, an
    unreadable answer or a full disk must leave the old one in place.
    """
    part = segment.with_name(f".{segment.name}.part")
    try:
        part.write_bytes(audio)
        _read_wav(part)  # raises if the answer is not a readable WAV
        for stale in segment.parent.glob(glob.escape(prefix) + "*"):
            stale.unlink()
        part.replace(segment)
    finally:
        part.unlink(missing_ok=True)


def _segment_key(
    provider: str,
    model_id: str | None,
    voice_id: str,
    line: ScriptLine,
    output_format: str,
    language_code: str | None,
    speed: float | None = None,
) -> str:
    sent: list = [provider, model_id, voice_id, line.text, line.prompt]
    # Defaults stay out of the hash, so caches made before these options existed stay valid.
    options = {"format": output_format, "language": language_code, "speed": speed}
    extras = {k: v for k, v in options.items() if v not in (None, "wav")}
    if extras:
        sent.append(extras)
    return hashlib.sha256(json.dumps(sent).encode()).hexdigest()[:8]


def _safe_label(label: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", label) or "line"


def _read_wav(path: Path) -> tuple[wave._wave_params, bytes]:
    # Duration comes from the bytes actually read: streamed WAVs can carry a
    # placeholder frame count in their header.
    with wave.open(str(path), "rb") as w:
        return w.getparams(), w.readframes(w.getnframes())


def _trim_silence(
    params: wave._wave_params, data: bytes, trim: SilenceTrim, segment: Path
) -> tuple[bytes, float]:
    """Cut leading/trailing silence; return the audio and the seconds cut from the start."""
    if params.sampwidth != 2:
        raise ValueError(f"{segment.name}: silence trimming needs 16-bit PCM; pass trim=None")
    samples = array.array("h", data)
    loud = [i for i, v in enumerate(samples) if abs(v) > trim.threshold]
    if not loud:
        return data, 0.0
    channels = params.nchannels
    margin = round(trim.margin_s * params.framerate) * channels
    first = max(0, loud[0] - margin) // channels * channels
    last = min(len(samples), -(-(loud[-1] + 1 + margin) // channels) * channels)
    return samples[first:last].tobytes(), first / channels / params.framerate
