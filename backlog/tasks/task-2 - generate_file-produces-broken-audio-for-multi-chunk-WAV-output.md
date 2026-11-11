---
id: TASK-2
title: generate_file produces broken audio for multi-chunk WAV output
status: To Do
assignee: []
created_date: '2026-11-11T14:05:00Z'
labels: []
dependencies: []
references:
  - src/tts/client.py
  - src/tts/script.py
priority: high
type: bug
ordinal: 2000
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
