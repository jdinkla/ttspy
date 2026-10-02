---
id: TASK-1
title: >-
  Script → timed-track layer: synthesize an ordered script into one track with
  per-line timing
status: In Progress
assignee:
  - '@claude'
created_date: '2026-10-02 13:20'
updated_date: '2026-10-02 13:22'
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
- [ ] #1 A script of ordered lines (text, optional voice, prompt, pause after) synthesizes into one track plus per-line start/duration
- [ ] #2 Each line is sent with its neighbours as prosody context where the provider supports it
- [ ] #3 Segments are cached by a hash of what was sent (provider, model, voice, text, prompt); a changed line re-synthesizes, unchanged lines are reused without API calls
- [ ] #4 Leading/trailing silence trimming is available and configurable, so the configured pause is the gap actually heard
- [ ] #5 Segments with mismatched WAV formats fail with a clear error
- [ ] #6 Unit tests with a fake provider, no API keys; a tagged release consumers can pin
<!-- AC:END -->
