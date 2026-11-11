---
id: TASK-3
title: Chunker counts characters while provider limits are bytes
status: To Do
assignee: []
created_date: '2026-11-11T14:05:00Z'
labels: []
dependencies: []
references:
  - src/tts/text_utils.py
  - src/tts/client.py
  - src/tts/providers/google.py
priority: medium
type: bug
ordinal: 3000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
generate_file passes capabilities.max_text_bytes to split_text_into_chunks(max_chars=...), which measures len(str). Non-ASCII text exceeds the byte limit: German prose is ~1.24x bytes per char (4500 chars -> 5600 UTF-8 bytes measured), so a "full" Google chunk at 4000 declared bytes is ~5000 bytes and may be rejected by the API. Limits differ per provider in unit as well: Google documents bytes, OpenAI (4096) and ElevenLabs document characters, and ElevenLabs limits vary by model (eleven_v3 is lower than 5000, verify). The fix should make the unit explicit rather than just encoding everything.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Each provider declares its text limit with an explicit unit (bytes or characters), verified against current official docs
- [ ] #2 Chunks produced for a provider never exceed its limit in that unit, including for multi-byte text (umlauts, CJK, emoji)
- [ ] #3 Sentence-level fallback still applies when a single paragraph exceeds the limit
- [ ] #4 Tests cover multi-byte text near the limit for a byte-limited provider
<!-- AC:END -->
