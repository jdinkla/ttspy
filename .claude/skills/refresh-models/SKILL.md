---
name: refresh-models
description: Find newly released (or retired) TTS models for ttspy's providers (OpenAI, ElevenLabs, Google), compare with model_config.yaml, check what each swap breaks in the provider code, and propose edits. Combines `tts audit` live signal with official-docs research. Proposes only; applies after the user confirms. Use when model lists look stale, a provider announces a model, or `tts audit` reports drift.
user-invocable: true
args:
  - name: provider
    description: "Provider to check: openai, elevenlabs, google, or 'all'. Optional — defaults to 'all'."
---

# Refresh TTS models

Keep `src/tts/model_config.yaml` and each provider's `_BUILTIN_MODELS`
fallback in line with what providers offer, without adding models the code
can't drive correctly.

**Propose, then stop.** No edits until the user confirms.

## Arguments

`provider` selects the scope; **if omitted, use `all`** rather than asking.
An unknown value: list the valid options and stop.

| Argument | Config entry | Live signal (`tts audit`) | Docs |
|---|---|---|---|
| `openai` | `providers.openai` | yes (`/v1/models`, filtered on `tts`) | `developers.openai.com` (text-to-speech guide, models, changelog) |
| `elevenlabs` | `providers.elevenlabs` | yes | `elevenlabs.io/docs` (models page, changelog) |
| `google` | `providers.google` | **no**, docs only | `cloud.google.com/text-to-speech/docs` (Chirp 3 HD, Gemini-TTS, release notes) |
| `all` | all of the above | | run each in sequence |

**Hosts known to fail when fetched — use the alternative, don't retry:**

| Don't fetch | Use instead | Why |
|---|---|---|
| `platform.openai.com/docs/...` | `developers.openai.com/api/docs/...` | returns 403 to fetchers |

If any fetch returns 4xx, do not retry that URL; switch to an alternative or
to search-result snippets. When you find another failing host, add it to
this table.

## Steps

1. **Show the current state.** For each provider in scope, print `models` and
   `default_model` from `model_config.yaml`, and flag any mismatch with that
   provider's `_BUILTIN_MODELS` in `src/tts/providers/<name>.py` (they must
   stay in lockstep).

2. **Collect live signal.** Run `uv run tts audit --format json`, adding
   `--provider <name>` when a single provider is in scope.
   - Needs `OPENAI_API_KEY`, `ELEVENLABS_API_KEY` and Google credentials
     (`.envrc` via direnv). Only list endpoints are called.
   - `added` means live but not declared; `removed` means declared but not live.
   - OpenAI lists dated snapshots (`gpt-4o-mini-tts-YYYY-MM-DD`). A snapshot
     is not automatically worth declaring.
   - A provider error (bad key, network) is missing signal, not "no drift".
     Say so in the summary.

3. **Research official docs.** Your memory of model names is stale by
   definition, so search (provider docs first, then
   `<provider> text-to-speech model id <year>`) and fetch the pages. Extract
   exact API ids, not marketing names. For each candidate record:
   - GA / preview / deprecated status, with dates
   - the text limit **and its unit** (bytes vs characters)
   - supported output formats
   - prompt / instructions / style support
   - voice naming and languages
   - the minimum SDK version

   Cite a URL for each fact.

4. **Compare and check what a swap breaks.** For each entry and candidate:
   - Is the current id still offered? Is there a newer like-for-like
     successor (stable replacing preview counts)?
   - Recommend the newest like-for-like model even if earlier notes say
     defaults were kept. That was a past decision, not a standing policy.
     Ask only when there are two genuinely different successors, and give
     a recommendation.
   - Grep the code for the current and proposed ids:
     `grep -rn "<id>" src/tts/ tests/tts/`. Model behaviour is name-based:
     - **Google** `_is_gemini_model` (`gemini*`): short voice names,
       `model_name` and prompt. Anything else takes the Chirp path with
       prefixed voice names, so a new non-Gemini, non-Chirp family needs code.
     - **OpenAI** `_supports_instructions` (`gpt-*`): gets the prompt as
       `instructions`. `tts-1*` ignore it.
     - **ElevenLabs**: one `max_text_bytes=5000` for all models. A model
       with a lower limit (e.g. v3) needs code.
   - Read each candidate's migration or "what's new" notes for request
     parameters it rejects or newly requires. Put these in the proposal,
     not just the id change.
   - Classify each candidate: **config-only** (existing paths fit),
     **needs-code** (routing/params/limits/formats differ), **needs-sdk**
     (pinned SDK too old), **retire**, or **skip** (dup snapshot, non-TTS;
     say why). When unsure whether a model is a successor or a sibling,
     mark it `? check manually` instead of recommending.

5. **Present a summary table per provider:**

   ```
   Provider: google  (live signal: none — docs only)

   Model                          Status                 Class        Evidence
   ─────                          ──────                 ─────        ────────
   chirp3-hd (default)            ✓ up to date           —            <url>
   gemini-2.5-flash-tts           ✓ up to date           —            <url>
   gemini-3.1-flash-tts-preview   ⚠ stable available     config-only  <url>
   gemini-X-tts                   + new                  needs-code   <url>
   ```

   Status: `✓ up to date`, `⚠ update available`, `+ new`,
   `✗ deprecated/removed`, `? unknown / check manually`.

   Then call out, separately:
   - **Default-model changes are consumer-visible.** `script.py` hashes the
     *passed* `model_id`. Consumers using the default (movie2,
     Polyptych-media-creator) keep their cached segments and synthesize
     only new or edited lines with the new model, which gives mixed-model
     tracks. Still recommend the change if it's warranted, with this
     warning, and suggest consumers pin `model_id` first.
   - Removals of ids a consumer might pass explicitly.

6. **Show the exact diff** for `model_config.yaml` and `_BUILTIN_MODELS`,
   and ask whether to apply. needs-code and needs-sdk items become proposed
   Backlog tasks; don't fold them into the config change.

## After the user confirms

1. Edit `model_config.yaml` and `_BUILTIN_MODELS` in lockstep (same list,
   same default). Update tests that assert model lists
   (`tests/tts/test_*_provider.py`, `tests/tts/test_model_config.py`).
2. Run `just test` and `just lint`.
3. **Live smoke call per changed model.** Unit tests mock the SDKs and
   can't catch rejected parameters:
   `uv run tts -p <provider> test <voice> -m <model> -o <scratch-dir>/<model>.<ext>`
   (OpenAI voice `alloy`, also once with `--prompt`; Google: a Chirp or
   Gemini voice name plus `--language`; ElevenLabs: a voice id from
   `uv run tts -p elevenlabs voices`). Confirm the file plays.
4. Re-run `uv run tts audit` and confirm the accepted drift is gone and any
   remaining drift is explained.
5. Create the agreed Backlog tasks (follow
   `backlog instructions task-creation`), then commit the config change on
   its own.

## Notes

- Model ids are bare provider-native ids. Don't add routing prefixes.
- Prefer GA over preview when both exist, but call out behaviour
  differences (limits, formats, voices).
- `$TTSPY_MODEL_CONFIG` can point consumers at an external YAML, so the
  packaged file is only the default. Mention this if a consumer needs a
  model before a ttspy release.
