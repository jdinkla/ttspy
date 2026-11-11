---
id: TASK-4
title: Upgrade openai SDK from 2.x to 3.x
status: To Do
assignee: []
created_date: '2026-11-11T14:17:00Z'
labels: []
dependencies: []
references:
  - src/tts/providers/openai.py
  - tests/tts/test_openai_provider.py
  - pyproject.toml
priority: medium
type: chore
ordinal: 4000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
pyproject pins openai>=2.0,<3.0; locked at 2.54 while 3.x is current (3.46 as of 2026-11-11). Staying on 2.x means missing fixes and, eventually, new TTS models or parameters that need a 3.x client. The library uses only a small surface (OpenAI(api_key=...), audio.speech.create with model/voice/input/response_format/instructions, response.content, models.list), but the major version may change any of these. Read the official migration notes / changelog before changing code; do not assume 2.x semantics carry over. Consumers (movie2, Polyptych-media-creator) install ttspy, so the new range also constrains them.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Breaking changes between openai 2.x and 3.x relevant to the used surface are documented in the task notes, with links to the official source
- [ ] #2 pyproject.toml requires openai 3.x and uv.lock resolves to it
- [ ] #3 OpenAI provider tests pass, with mocks updated to the 3.x response shapes where they changed
- [ ] #4 A live smoke test (tts test or generate with the openai provider) produces playable audio, including with a prompt on gpt-4o-mini-tts
- [ ] #5 tts audit --provider openai still lists models correctly
<!-- AC:END -->
