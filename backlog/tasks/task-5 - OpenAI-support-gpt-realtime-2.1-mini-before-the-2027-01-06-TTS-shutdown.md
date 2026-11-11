---
id: TASK-5
title: 'OpenAI: support gpt-realtime-2.1-mini before the 2027-01-06 TTS shutdown'
status: To Do
assignee: []
created_date: '2026-11-11T14:48:00Z'
due_date: '2026-12-15'
labels: []
dependencies: []
references:
  - https://developers.openai.com/api/docs/deprecations
  - https://developers.openai.com/api/docs/guides/text-to-speech
priority: high
ordinal: 5000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
OpenAI deprecated every model on /v1/audio/speech (`gpt-4o-mini-tts` and its snapshots, `tts-1`, `tts-1-hd`); they shut down on 2027-01-06. The named successor, `gpt-realtime-2.1-mini`, is only reachable via the Realtime API (WebSocket), not /v1/audio/speech, so a config edit cannot cover it. After the shutdown the OpenAI provider stops working entirely. Consumers that pin `gpt-4o-mini-tts` explicitly: movie2 (4 videos via script.yaml `model:`) and Polyptych-media-creator (audio-presets.yaml). Their cached script.py segments keep working, but any new or edited line will fail. Switching model also changes the script.py segment hash, so migrating a video re-synthesizes all its lines. Related: TASK-4 (openai SDK 3.x) may be a prerequisite; check which SDK version exposes the Realtime client needed.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 OpenAI provider can synthesize speech with `gpt-realtime-2.1-mini`, including voice prompt mapped to its instruction mechanism
- [ ] #2 WAV output works so `synthesize_script` timing and trimming still function
- [ ] #3 model_config.yaml and `_BUILTIN_MODELS` list the new model; deprecated models are kept until shutdown, then removed
- [ ] #4 A live smoke call with the new model succeeds and the file plays
- [ ] #5 movie2 and Polyptych-media-creator owners have a migration note (what to change, the re-synthesis effect)
<!-- AC:END -->
