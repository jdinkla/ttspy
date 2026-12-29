---
id: TASK-2
title: generate_file produces broken audio for multi-chunk WAV output
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-11T14:05:00Z'
updated_date: '2026-12-29T10:07:57Z'
field_updated_at:
  status: '2026-12-29T10:07:57.335Z'
  assignee: '2026-12-29T10:07:57.335Z'
  content: '2026-12-29T10:07:57.335Z'
labels: []
dependencies: []
references:
  - src/tts/client.py
  - src/tts/script.py
priority: high
type: bug
ordinal: 2000
workflow_history:
  - at: '2026-12-29T10:07:57Z'
    from: To Do
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TTSClient.generate_file concatenates the raw bytes of every chunk. That is fine for MP3 (frame-based), but WAV outputs (Google LINEAR16, ElevenLabs wav_*, OpenAI wav) carry a RIFF header per chunk: the first header declares only chunk 1 data size, later headers end up as noise inside the data stream, and most players stop after chunk 1. Only shows up for texts longer than the provider byte limit, so short tests never hit it. script.py already parses/writes WAV correctly (16-bit PCM) and may be reusable. Decide whether non-concatenable formats (e.g. OGG_OPUS, raw pcm, MULAW/ALAW) are stitched, rejected, or left as-is.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Multi-chunk WAV output from generate_file is a single valid WAV file whose duration equals the sum of the chunk durations
- [ ] #2 Single-chunk output is byte-identical to the current behaviour
- [ ] #3 MP3 multi-chunk output keeps working
- [ ] #4 Behaviour for formats that cannot be safely concatenated is explicit (stitched, or a clear error) and documented
- [ ] #5 Tests cover multi-chunk WAV for at least one provider format, plus the single-chunk case
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Merging WAV chunks exists since 0.3.0 (join_audio); prove it through generate_file with a test.
2. generate_file: with more than one chunk, accept only formats that can be joined (MP3, WAV/LINEAR16, raw PCM). Others (OGG_OPUS, MULAW, ALAW) raise a ValueError before the first API call.
3. Tests for multi-chunk WAV and MP3, single chunk, and the error. Document in README.
<!-- SECTION:PLAN:END -->
