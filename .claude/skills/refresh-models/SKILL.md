---
name: refresh-models
description: Find newly released (or retired) TTS models for ttspy's providers (OpenAI, ElevenLabs, Google), evaluate each against the provider code, and propose model_config.yaml / code edits. Combines `tts audit` live signal with official-docs research. Proposes only; applies edits after the user confirms. Use when model lists look stale, a provider announces a model, or `tts audit` reports drift.
---

# Refresh provider models

Goal: keep `src/tts/model_config.yaml` (and each provider's `_BUILTIN_MODELS`
fallback) in line with what providers actually offer, without adding models
the code can't drive correctly.

**Propose, then stop.** Do not edit files until the user confirms the proposal.

## 1. Collect live signal

```bash
uv run tts audit --format json
```

- Needs `OPENAI_API_KEY`, `ELEVENLABS_API_KEY`, and Google credentials
  (`.envrc` via direnv). Only list endpoints are called, nothing is synthesized.
- `added`: live but not declared. `removed`: declared but not live.
- Google has no model-listing endpoint (`live_models: null`), so its signal
  comes from docs only.
- OpenAI's list is filtered by the substring `tts` and includes dated
  snapshots (e.g. `gpt-4o-mini-tts-2025-…`). A snapshot is not automatically
  worth declaring, so decide per candidate.
- A provider error (bad key, network) is missing signal, not "no drift".
  Report it.

## 2. Research official docs

Model knowledge from memory is stale by definition here, so search the web
(extended mode for recency) and read the provider's own pages:

- OpenAI: text-to-speech guide, models page, API changelog
- ElevenLabs: models page, changelog (per-model character limits differ)
- Google Cloud TTS: Chirp 3 HD and Gemini-TTS pages, release notes

Per candidate, record: exact model ID, GA/preview/deprecated status and dates,
text limit **and its unit** (bytes vs characters), supported output formats,
prompt/instructions/style support, voice naming, languages, and the minimum SDK
version that accepts it. Cite the URL for each fact.

## 3. Evaluate against the code

For each candidate, check whether the current provider code drives it
correctly. Classify it as one of:

| Class | Meaning | Action |
|---|---|---|
| config-only | Existing code paths fit | YAML + `_BUILTIN_MODELS` |
| needs-code | Routing, params, limits or formats differ | Backlog task, not a silent YAML add |
| needs-sdk | Pinned SDK too old or major bump needed | Backlog task, bump in lockstep |
| retire | Deprecated/removed upstream | Remove; check the default isn't it |
| skip | Not useful (dup snapshot, non-TTS, region-only) | Note why |

Code facts to check:

- **Google**: engine routing is name-based (`_is_gemini_model`: `gemini*` →
  short voice names + `model_name` + prompt; else Chirp-style prefixed voice
  names). A new non-Gemini, non-Chirp family needs code.
- **OpenAI**: `instructions` are sent only when `_supports_instructions`
  (`gpt-*`) matches; `tts-1*` ignore them. Check the response formats against
  `capabilities.audio_formats`.
- **ElevenLabs**: `max_text_bytes=5000` is one value for all models. A model
  with a lower limit (e.g. v3) is a needs-code finding (see the chunker
  bytes-vs-chars task in Backlog).
- `capabilities` beyond models/default (formats, limits, flags) live in
  provider code, not YAML.

## 4. Propose

Present one table per provider: candidate, class, evidence (URL), proposed
edit. Then list separately:

- **Default-model changes.** These are consumer-visible. `script.py` hashes
  the *passed* `model_id`, so consumers relying on the default (movie2,
  Polyptych-media-creator) keep their cached segments and synthesize only
  new/edited lines with the new model. The result is mixed-model tracks.
  Recommend a default change only with that warning, and suggest consumers
  pin the model explicitly first.
- Removals of models a consumer might pass explicitly.

## 5. Apply (after confirmation only)

1. Edit `src/tts/model_config.yaml` and the provider's `_BUILTIN_MODELS` in
   lockstep (same list, same default).
2. Update tests that assert model lists (`tests/tts/test_*_provider.py`,
   `tests/tts/test_model_config.py`).
3. Run `just test` and `just lint`, then `uv run tts audit` and confirm the
   accepted drift is gone and any remaining drift is explained.
4. needs-code / needs-sdk items become Backlog tasks (follow the Backlog
   creation guide); don't fold them into the config commit.
5. Commit config changes separately from anything else.
