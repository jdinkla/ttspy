"""Tests for tts.script — synthesize_script with a fake client producing synthetic WAVs."""

import array
import hashlib
import io
import json
import wave
from pathlib import Path

import pytest

from tts.models import TTSResult
from tts.script import ScriptLine, SilenceTrim, synthesize_script

RATE = 24000


def make_wav(
    lead_s: float = 0.2,
    speech_s: float = 1.0,
    tail_s: float = 0.3,
    amplitude: int = 5000,
    rate: int = RATE,
    channels: int = 1,
    sampwidth: int = 2,
    noise: int = 0,
) -> bytes:
    """Silence (or low noise), a square-ish tone, silence."""
    def frames(seconds: float, level: int) -> list[int]:
        n = round(seconds * rate) * channels
        return [level if (i // channels) % 2 else -level for i in range(n)]

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(sampwidth)
        w.setframerate(rate)
        if sampwidth == 2:
            samples = frames(lead_s, noise) + frames(speech_s, amplitude) + frames(tail_s, noise)
            w.writeframes(array.array("h", samples).tobytes())
        else:
            n = round((lead_s + speech_s + tail_s) * rate) * channels
            w.writeframes(b"\x80" * n)
    return buf.getvalue()


class FakeClient:
    """Stands in for TTSClient: records calls, returns WAVs chosen per text."""

    provider_name = "fake"

    def __init__(self, wav_for=None):
        self.calls: list[dict] = []
        self.wav_for = wav_for or (lambda _text: make_wav())

    def generate_audio(self, **kwargs) -> TTSResult:
        self.calls.append(kwargs)
        return TTSResult(
            audio_data=self.wav_for(kwargs["text"]),
            mime_type="audio/wav",
            provider="fake",
            model="fake-model",
        )


def run(client, lines, tmp_path: Path, **kwargs):
    return synthesize_script(
        client,
        lines,
        voice_id="v1",
        segments_dir=tmp_path / "segments",
        output_path=tmp_path / "track.wav",
        **kwargs,
    )


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


class TestTiming:
    def test_durations_starts_and_total(self, tmp_path):
        lines = [ScriptLine("One.", pause_after_s=0.5), ScriptLine("Two.", pause_after_s=0.25)]
        track = run(FakeClient(), lines, tmp_path)

        speech = 1.0 + 2 * 0.04  # tone plus the margin kept on both sides
        first, second = track.lines
        assert first.start_s == 0.0
        assert first.duration_s == pytest.approx(speech, abs=1e-3)
        assert second.start_s == pytest.approx(speech + 0.5, abs=1e-3)
        assert track.total_s == pytest.approx(2 * speech + 0.75, abs=1e-3)

    def test_track_file_length_matches_total(self, tmp_path):
        lines = [ScriptLine("One.", pause_after_s=0.5), ScriptLine("Two.")]
        track = run(FakeClient(), lines, tmp_path)
        assert wav_duration(track.path) == pytest.approx(track.total_s, abs=1e-3)

    def test_trimmed_start_maps_segment_times_into_the_track(self, tmp_path):
        track = run(FakeClient(lambda _: make_wav(lead_s=0.5)), [ScriptLine("One.")], tmp_path)
        assert track.lines[0].trimmed_start_s == pytest.approx(0.5 - 0.04, abs=1e-3)

    def test_pause_is_silence(self, tmp_path):
        track = run(FakeClient(), [ScriptLine("One.", pause_after_s=0.5), ScriptLine("Two.")], tmp_path)
        with wave.open(str(track.path), "rb") as w:
            w.setpos(round((track.lines[0].duration_s + 0.1) * RATE))
            gap = array.array("h", w.readframes(round(0.3 * RATE)))
        assert max(abs(v) for v in gap) == 0

    def test_empty_script_raises(self, tmp_path):
        with pytest.raises(ValueError, match="no lines"):
            run(FakeClient(), [], tmp_path)

    def test_on_line_called_per_line(self, tmp_path):
        seen = []
        lines = [ScriptLine("One.", label="a"), ScriptLine("Two.", label="b")]
        run(FakeClient(), lines, tmp_path, on_line=lambda line, t: seen.append((line.text, t.label, t.cached)))
        assert seen == [("One.", "a", False), ("Two.", "b", False)]


class TestRequests:
    def test_neighbours_sent_as_context(self, tmp_path):
        client = FakeClient()
        run(client, [ScriptLine("One."), ScriptLine("Two."), ScriptLine("Three.")], tmp_path)
        context = [(c["previous_text"], c["next_text"]) for c in client.calls]
        assert context == [(None, "Two."), ("One.", "Three."), ("Two.", None)]

    def test_line_voice_overrides_script_voice(self, tmp_path):
        client = FakeClient()
        run(client, [ScriptLine("One."), ScriptLine("Two.", voice_id="v2")], tmp_path)
        assert [c["voice_id"] for c in client.calls] == ["v1", "v2"]

    def test_passes_prompt_model_format_language(self, tmp_path):
        client = FakeClient()
        run(client, [ScriptLine("One.", prompt="calm")], tmp_path,
            model_id="m", output_format="LINEAR16", language_code="en-US")
        call = client.calls[0]
        assert (call["prompt"], call["model_id"], call["output_format"], call["language_code"]) == (
            "calm", "m", "LINEAR16", "en-US")


class TestCache:
    def test_unchanged_script_makes_no_calls(self, tmp_path):
        lines = [ScriptLine("One."), ScriptLine("Two.")]
        run(FakeClient(), lines, tmp_path)
        client = FakeClient()
        track = run(client, lines, tmp_path)
        assert client.calls == []
        assert all(t.cached for t in track.lines)

    def test_changed_line_resynthesizes_only_that_line(self, tmp_path):
        run(FakeClient(), [ScriptLine("One."), ScriptLine("Two."), ScriptLine("Three.")], tmp_path)
        client = FakeClient()
        run(client, [ScriptLine("One."), ScriptLine("Two, edited."), ScriptLine("Three.")], tmp_path)
        assert [c["text"] for c in client.calls] == ["Two, edited."]

    def test_changed_prompt_or_voice_resynthesizes(self, tmp_path):
        run(FakeClient(), [ScriptLine("One.")], tmp_path)
        client = FakeClient()
        run(client, [ScriptLine("One.", prompt="excited")], tmp_path)
        run(client, [ScriptLine("One.", prompt="excited", voice_id="v2")], tmp_path)
        assert len(client.calls) == 2

    def test_stale_segment_and_its_companions_are_removed(self, tmp_path):
        first = run(FakeClient(), [ScriptLine("One.", label="intro")], tmp_path)
        old = first.lines[0].segment
        old.with_suffix(".words.json").write_text("[]")
        second = run(FakeClient(), [ScriptLine("One, edited.", label="intro")], tmp_path)
        assert sorted(p.name for p in (tmp_path / "segments").iterdir()) == [second.lines[0].segment.name]

    @pytest.mark.parametrize("force", [False, True], ids=["edited", "force"])
    @pytest.mark.parametrize("answer", [ConnectionError("offline"), b"\xff\xfb\x90\x00" * 100, b"RIFF broken"],
                             ids=["request-fails", "not-wav", "broken-wav"])
    def test_failed_synthesis_keeps_the_old_segment(self, tmp_path, answer, force):
        """A take is paid for and can't be repeated: it goes only when its successor is there."""
        segment = run(FakeClient(), [ScriptLine("One.")], tmp_path).lines[0].segment
        segment.with_suffix(".words.json").write_text("[]")
        before = {p.name: p.read_bytes() for p in segment.parent.iterdir()}

        def fail(_text):
            if isinstance(answer, Exception):
                raise answer
            return answer

        with pytest.raises((ConnectionError, ValueError, wave.Error, EOFError)):
            run(FakeClient(fail), [ScriptLine("One." if force else "One, edited.")], tmp_path, force=force)
        assert {p.name: p.read_bytes() for p in segment.parent.iterdir()} == before

    def test_force_replaces_the_take_and_removes_its_companions(self, tmp_path):
        old = run(FakeClient(), [ScriptLine("One.")], tmp_path).lines[0].segment
        old.with_suffix(".words.json").write_text("[]")
        louder = make_wav(amplitude=9000)
        new = run(FakeClient(lambda _: louder), [ScriptLine("One.")], tmp_path, force=True).lines[0].segment
        assert new == old and new.read_bytes() == louder
        assert list(new.parent.iterdir()) == [new]

    def test_force_resynthesizes_everything(self, tmp_path):
        lines = [ScriptLine("One."), ScriptLine("Two.")]
        run(FakeClient(), lines, tmp_path)
        client = FakeClient()
        run(client, lines, tmp_path, force=True)
        assert len(client.calls) == 2

    def test_segment_name_matches_movie2_scheme(self, tmp_path):
        # movie2's narrate.py named segments this way; keeping it keeps its cache valid.
        track = run(FakeClient(), [ScriptLine("Hello there.", prompt="warm", label="intro")], tmp_path)
        sent = ["fake", None, "v1", "Hello there.", "warm"]
        expected = hashlib.sha256(json.dumps(sent).encode()).hexdigest()[:8]
        assert track.lines[0].segment.name == f"00-intro-{expected}.wav"

    def test_non_default_format_and_language_change_the_key(self, tmp_path):
        a = run(FakeClient(), [ScriptLine("One.")], tmp_path / "a").lines[0].segment.name
        b = run(FakeClient(), [ScriptLine("One.")], tmp_path / "b", output_format="LINEAR16").lines[0].segment.name
        c = run(FakeClient(), [ScriptLine("One.")], tmp_path / "c", language_code="de-DE").lines[0].segment.name
        assert len({a, b, c}) == 3

    def test_speed_is_sent_and_changes_the_key(self, tmp_path):
        client = FakeClient()
        plain = run(client, [ScriptLine("a")], tmp_path).lines[0].segment.name
        slow = run(client, [ScriptLine("a")], tmp_path, speed=0.8).lines[0].segment.name
        assert "speed" not in client.calls[0]
        assert client.calls[1]["speed"] == 0.8
        assert plain != slow

    def test_label_is_made_safe_for_file_names(self, tmp_path):
        track = run(FakeClient(), [ScriptLine("One.", label="Host A/[1]")], tmp_path)
        assert track.lines[0].segment.name.startswith("00-Host-A-1-")


class TestTrim:
    def test_no_trim_keeps_the_segment(self, tmp_path):
        track = run(FakeClient(), [ScriptLine("One.")], tmp_path, trim=None)
        assert track.lines[0].duration_s == pytest.approx(1.5, abs=1e-3)
        assert track.lines[0].trimmed_start_s == 0.0

    def test_threshold_decides_what_counts_as_silence(self, tmp_path):
        noisy = FakeClient(lambda _: make_wav(noise=300))
        kept = run(noisy, [ScriptLine("One.")], tmp_path / "a")  # 300 is above -45.2 dBFS (180)
        cut = run(noisy, [ScriptLine("One.")], tmp_path / "b", trim=SilenceTrim(threshold_dbfs=-30))
        assert kept.lines[0].duration_s == pytest.approx(1.5, abs=1e-3)
        assert cut.lines[0].duration_s == pytest.approx(1.08, abs=1e-3)

    def test_margin_is_configurable(self, tmp_path):
        track = run(FakeClient(), [ScriptLine("One.")], tmp_path, trim=SilenceTrim(margin_s=0.1))
        assert track.lines[0].duration_s == pytest.approx(1.2, abs=1e-3)

    def test_default_threshold_is_180_in_16_bit(self):
        assert SilenceTrim().threshold == 180

    def test_all_silent_segment_is_kept(self, tmp_path):
        track = run(FakeClient(lambda _: make_wav(amplitude=0)), [ScriptLine("One.")], tmp_path)
        assert track.lines[0].duration_s == pytest.approx(1.5, abs=1e-3)

    def test_stereo_trims_on_frame_boundaries(self, tmp_path):
        client = FakeClient(lambda _: make_wav(channels=2))
        track = run(client, [ScriptLine("One.", pause_after_s=0.1), ScriptLine("Two.")], tmp_path)
        assert track.lines[0].duration_s == pytest.approx(1.08, abs=1e-3)
        assert wav_duration(track.path) == pytest.approx(track.total_s, abs=1e-3)

    def test_trimming_non_16_bit_raises(self, tmp_path):
        client = FakeClient(lambda _: make_wav(sampwidth=1))
        with pytest.raises(ValueError, match="16-bit"):
            run(client, [ScriptLine("One.")], tmp_path)

    def test_non_16_bit_works_without_trim(self, tmp_path):
        client = FakeClient(lambda _: make_wav(sampwidth=1))
        track = run(client, [ScriptLine("One.", pause_after_s=0.5)], tmp_path, trim=None)
        with wave.open(str(track.path), "rb") as w:
            assert set(w.readframes(w.getnframes())) == {0x80}


class TestFormats:
    def test_mismatched_formats_raise(self, tmp_path):
        client = FakeClient(lambda text: make_wav(rate=24000 if text == "One." else 44100))
        with pytest.raises(ValueError, match=r"01-line-.*differs"):
            run(client, [ScriptLine("One."), ScriptLine("Two.")], tmp_path)

    def test_non_wav_output_raises_and_is_not_cached(self, tmp_path):
        client = FakeClient(lambda _: b"\xff\xfb\x90\x00" * 100)
        with pytest.raises(ValueError, match="did not produce WAV"):
            run(client, [ScriptLine("One.")], tmp_path, output_format="mp3")
        assert list((tmp_path / "segments").iterdir()) == []
