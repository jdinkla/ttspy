---
id: TASK-1
title: >-
  Script → timed-track layer: synthesize an ordered script into one track with
  per-line timing
status: Done
assignee:
  - '@claude'
created_date: '2026-10-02 13:20'
updated_date: '2026-10-02 13:52'
labels: []
dependencies: []
references:
  - /Users/jdinkla/repositories/movie2/narrate.py
  - >-
    /Volumes/JD/repositories/Polyptych-media-creator/src/polyptych_x/audio_synthesis.py
priority: medium
type: feature
ordinal: 1000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Two consumers synthesize a script line by line with ttspy and stitch the segments into one track with measured timing, each with its own ~100 lines of near-identical code:

- movie2 `narrate.py` (narrated explainer videos): per-cue synthesis with `previous_text`/`next_text`, content-hash segment cache, leading/trailing silence trim (-45 dBFS, 40 ms margin), `pause_after_s` gaps, WAV concat, start/duration per cue.
- Polyptych-media-creator `src/polyptych_x/audio_synthesis.py` `synthesize_episode` (audio pipeline): per-line voice by speaker, per-line prompt, segment reuse, WAV/raw concat, start/duration per line. It does not pass neighbour text and caches by position, so edited lines silently reuse stale audio.

Keeping two copies means fixes (trimming, caching) drift. Decided by Jörn 2026-10-02: the generic part moves into ttspy; both consumers become thin adapters. Speech-to-text (Whisper word times) stays out of ttspy (STT ≠ TTS); movie2 keeps it.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A script of ordered lines (text, optional voice, prompt, pause after) synthesizes into one track plus per-line start/duration
- [x] #2 Each line is sent with its neighbours as prosody context where the provider supports it
- [x] #3 Segments are cached by a hash of what was sent (provider, model, voice, text, prompt); a changed line re-synthesizes, unchanged lines are reused without API calls
- [x] #4 Leading/trailing silence trimming is available and configurable, so the configured pause is the gap actually heard
- [x] #5 Segments with mismatched WAV formats fail with a clear error
- [x] #6 Unit tests with a fake provider, no API keys; a tagged release consumers can pin
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. New module `src/tts/script.py`: `ScriptLine(text, voice_id=None, prompt=None, pause_after_s=0, label=None)`, `SilenceTrim(threshold_dbfs=-45.2, margin_s=0.04)`, `LineTiming(index, label, start_s, duration_s, trimmed_start_s, segment)`, `TimedTrack(path, lines, total_s)`, and `synthesize_script(client, lines, *, voice_id, segments_dir, output_path, model_id=None, output_format="wav", language_code=None, trim=SilenceTrim(), force=False, log=None)`. Exported from `tts`.
2. WAV only: timing and trimming need PCM. Works with OpenAI `wav`, Google `LINEAR16` (WAV container) and ElevenLabs `wav_*` (added to its audio_formats; the SDK supports them on the non-streaming `convert` endpoint ttspy uses). A non-RIFF segment fails with a clear error naming the format.
3. Cache: segment name `<nn>-<label>-<hash8>.wav`, hash = sha256 of JSON [provider, model, voice, text, prompt], the same scheme as movie2 `narrate.py`, so movie2's existing cache stays valid. Neighbour text is sent but not hashed, so editing one line does not re-synthesize its neighbours. Stale files of the same `<nn>-<label>-` prefix are removed (including companions like `.words.json`).
4. Trim, concat, pauses and the format-mismatch check are ported from narrate.py (bytes-read duration, not header frame count). `TTSClient.provider_name` property added for the hash.
5. Tests `tests/tts/test_script.py` with a fake client producing synthetic WAVs: timing/pauses, neighbour text, cache hit/miss/stale cleanup, trim on/off and threshold, format mismatch, non-WAV error. Equivalence check: run against movie2's cached segments and compare with its committed timeline.json.
6. Docs (README, CLAUDE.md), version 0.2.0, tag v0.2.0 (push after Jörn's OK).
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented in 6610148: src/tts/script.py (synthesize_script, ScriptLine, SilenceTrim, LineTiming, TimedTrack), TTSClient.provider_name, ElevenLabs wav_* formats + MIME type, README/CLAUDE.md, version 0.2.0.

Verification:
- uv run pytest tests/: 227 passed. tests/tts/test_script.py (fake client, synthetic WAVs, no keys) covers timing/pauses/total, trimmed_start_s, neighbour context, per-line voice, prompt/model/format/language pass-through, cache hit/miss, stale + companion cleanup, force, movie2 segment-name compatibility, threshold/margin/off, all-silent, stereo frame alignment, non-16-bit, mismatched formats, non-WAV (not cached).
- Real data: rebuilt movie2 how-to-make-videos from its cached segments with a client that aborts on any API call: 6/6 cached, start/duration identical to the committed timeline.json (0.000 s), narration.wav byte-identical.

Not verified: a live ElevenLabs wav_* request (needs a paid call; account tier support unknown). Neighbour text gating per provider is TTSClient behaviour already covered by test_client.

Decisions: WAV only (approved by Jörn); neighbour text sent but not hashed; output format and language enter the hash only when non-default, to keep movie2 cache-compatible; trimming a non-16-bit segment raises instead of silently skipping (narrate.py skipped).

Released: signed tag v0.2.0 -> 6610148, pushed. Verified pinnable: fresh uv env installed ttspy @ git+ssh://git@github.com/jdinkla/ttspy.git@v0.2.0 (version 0.2.0) and imported synthesize_script.

Live ElevenLabs check (2026-10-02, after release): wav_44100 -> 403 "only available on the Pro tier and above" on Jörn's account. wav_24000 works through synthesize_script: RIFF, mono 16-bit 24 kHz; trim 0.03 s/line; track length = total_s (5.49 s); second run fully cached. Docs/error message now recommend wav_24000 (commit after v0.2.0; no code change).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added `synthesize_script` (src/tts/script.py): ordered `ScriptLine`s -> one WAV track with per-line start/duration/trimmed_start, per-line synthesis with neighbour context, content-hash segment cache (movie2-compatible naming), configurable silence trim, format-mismatch and non-WAV errors. ElevenLabs gained wav_* formats so all providers can produce timed tracks. Released as v0.2.0.

Verified: 227 tests pass without API keys; rebuilding movie2 how-to-make-videos from its cache made no API calls and reproduced timeline.json and narration.wav exactly; v0.2.0 installs from GitHub. Not verified: a live ElevenLabs wav_* request.

Unblocks movie2 TASK-2 and Polyptych-media-creator TASK-120.
<!-- SECTION:FINAL_SUMMARY:END -->
