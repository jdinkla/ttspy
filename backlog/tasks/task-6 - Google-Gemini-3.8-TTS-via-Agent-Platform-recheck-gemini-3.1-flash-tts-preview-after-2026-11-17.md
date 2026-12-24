---
id: TASK-6
title: >-
  Google: Gemini 3.8 TTS via Agent Platform; recheck
  gemini-3.1-flash-tts-preview after 2026-11-17
status: To Do
assignee: []
created_date: '2026-11-11T14:48:00Z'
updated_date: '2026-12-24T11:04:10Z'
field_updated_at:
  content: '2026-12-24T11:04:10.343Z'
labels: []
dependencies: []
references:
  - https://docs.cloud.google.com/text-to-speech/docs/gemini-tts
  - https://ai.google.dev/gemini-api/docs/deprecations
priority: medium
ordinal: 6000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Gemini 3.8 Flash TTS and Gemini 3.8 Flash-Lite TTS (`gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`, GA 2026-09-22) are only available through the Agent Platform API; the Cloud TTS docs say they "aren't available through the Cloud Text-to-Speech API", which is what our Google provider uses. Separately, the Gemini API deprecations page lists `gemini-3.1-flash-tts-preview` for shutdown on 2026-11-17 with the 3.8 models as replacement; that page is scoped to the Gemini API and the Cloud TTS docs state no shutdown, so it is unknown whether our declared `gemini-3.1-flash-tts-preview` breaks. Google has no model-list endpoint, so `tts audit` cannot detect this.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 After 2026-11-17, a live smoke call with `gemini-3.1-flash-tts-preview` via Cloud TTS is run; if it fails, the model is removed from model_config.yaml and `_BUILTIN_MODELS`
- [ ] #2 Decision recorded on whether to add an Agent Platform engine path for the 3.8 models (or wait for Cloud TTS availability)
- [ ] #3 If added: 3.8 models synthesize via the Google provider with voice names and prompt, and WAV output works for script.py
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-24: live calls through Cloud TTS were inconclusive. gemini-3.1-flash-tts-preview, gemini-2.5-flash-tts and gemini-2.5-pro-tts all return 403 (aiplatform.endpoints.predict denied) with the configured GOOGLE_API_KEY, so the failure says nothing about the preview model. chirp3-hd works with the same key. AC #1 needs credentials with that permission.
<!-- SECTION:NOTES:END -->
