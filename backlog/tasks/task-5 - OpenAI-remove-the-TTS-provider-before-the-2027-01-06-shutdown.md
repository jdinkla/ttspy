---
id: TASK-5
title: 'OpenAI: remove the TTS provider before the 2027-01-06 shutdown'
status: Done
assignee: []
created_date: '2026-11-11T14:48:00Z'
updated_date: '2026-12-24T11:04:23Z'
field_updated_at:
  content: '2026-12-24T11:04:23.439Z'
  status: '2026-12-24T11:04:23.439Z'
due_date: '2026-12-15'
labels: []
dependencies: []
references:
  - https://developers.openai.com/api/docs/deprecations
  - https://developers.openai.com/api/docs/guides/text-to-speech
priority: high
ordinal: 5000
workflow_history:
  - at: '2026-12-24T11:04:23Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
OpenAI deprecated every model on /v1/audio/speech (`gpt-4o-mini-tts` and its snapshots, `tts-1`, `tts-1-hd`); they shut down on 2027-01-06. The named successor, `gpt-realtime-2.1-mini`, is only reachable via the Realtime API (WebSocket), not /v1/audio/speech, so a config edit cannot cover it. After the shutdown the OpenAI provider stops working entirely. Consumers that pin `gpt-4o-mini-tts` explicitly: movie2 (4 videos via script.yaml `model:`) and Polyptych-media-creator (audio-presets.yaml). Their cached script.py segments keep working, but any new or edited line will fail. Switching model also changes the script.py segment hash, so migrating a video re-synthesizes all its lines. Related: TASK-4 (openai SDK 3.x) may be a prerequisite; check which SDK version exposes the Realtime client needed.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The OpenAI provider, its model config and the openai dependency are removed
- [x] #2 Unit tests and lint pass without the openai package installed
- [x] #3 Docs and the refresh-models skill no longer list OpenAI as a provider
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Owner decision 2026-12-24: do not build the Realtime path; drop the OpenAI provider instead. The original scope in the description (support gpt-realtime-2.1-mini, migration notes for consumers) no longer applies, and the acceptance criteria were replaced.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Removed OpenAIProvider, its config entry, its tests and the openai dependency (commit de3b9cb). 204 tests and ruff pass in a venv without the openai package. Breaking for anyone who passes provider="openai"; not released yet.
<!-- SECTION:FINAL_SUMMARY:END -->
