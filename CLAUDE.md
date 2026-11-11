# CLAUDE.md

## Project Overview

**ttspy** is a multi-provider text-to-speech Python library with CLI. It supports ElevenLabs, Google Cloud TTS (Chirp 3 HD + Gemini), and OpenAI (gpt-4o-mini-tts + legacy tts-1) through a unified interface.

## Tech Stack

- Python 3.11+, Pydantic 2, dataclasses
- Package manager: **uv**
- Build system: **Hatchling**
- Task runner: **just**
- Testing: **pytest** + pytest-cov

## Project Structure

```
src/tts/
  cli.py              # argparse CLI with subcommands (providers, voices, test, generate, audit)
  client.py            # TTSClient - high-level orchestration, chunking, usage logging
  models.py            # VoiceInfo (Pydantic), TTSResult, ProviderCapabilities (dataclasses)
  text_utils.py        # Markdown stripping, speech normalization, text chunking
  script.py            # synthesize_script: ordered lines -> one WAV track + per-line timing (cached, trimmed)
  model_config.py      # Loads per-provider model lists/defaults from model_config.yaml (built-in fallback)
  model_config.yaml    # Editable model catalog: providers.<name>.{models, default_model}
  providers/
    __init__.py        # Provider registry (get_provider, list_providers)
    base.py            # BaseTTSProvider ABC - interface + validation + API key + list_models default
    google.py          # Google Cloud TTS (Chirp3-HD + Gemini 2.5/3.1 models)
    elevenlabs.py      # ElevenLabs provider (v3, multilingual_v2, turbo_v2_5, flash_v2_5, turbo_v2)
    openai.py          # OpenAI provider (gpt-4o-mini-tts, tts-1-hd, tts-1)
tests/tts/             # Mirrors src structure, uses mocks (no real API calls)
```

## Common Commands

```bash
just build       # uv sync - install dependencies
just test        # uv run pytest tests/
just lint        # uv run ruff check src tests (config in pyproject.toml)
just coverage    # uv run pytest --cov=src/tts --cov-report=term --cov-report=html tests/
```

## Architecture Notes

- **Adapter pattern**: TTSClient adapts parameters based on each provider's `ProviderCapabilities` (e.g., only passes `prosody_context` to ElevenLabs; `voice_prompt` to Gemini and OpenAI — OpenAI's provider maps the prompt to its `instructions` parameter internally).
- **Registry pattern**: Providers registered in `providers/__init__.py`. Add new providers there.
- **Lazy initialization**: Provider SDK clients are created on first use and cached.
- **Script layer** (`script.py`): `synthesize_script` turns ordered `ScriptLine`s into one WAV track plus per-line `start_s`/`duration_s`/`trimmed_start_s`. Consumers: movie2 `narrate.py` (videos) and Polyptych-media-creator `audio_synthesis.py` (episodes); keep it generic, consumer specifics (speech-to-text, transcript formats, voice slots) stay in those repos. Segment names `<nn>-<label>-<hash8>.wav` and the hash (`[provider, model, voice, text, prompt]`, plus format/language only when not default) are a compatibility contract with movie2's existing cache: changing them re-synthesizes, and re-synthesized audio differs, which shifts every video's timeline. WAV only (timing and trimming need PCM); trimming only 16-bit.
- **Text pipeline**: markdown stripping -> speech normalization -> chunking (greedy paragraph accumulation with sentence-level fallback).
- **Usage logging**: Thread-safe JSONL logging in `TTSClient`.
- **Model config**: A provider's `models`/`default_model` come from `model_config.yaml` (loaded by `model_config.py`), not hardcoded lists. Resolution: `$TTSPY_MODEL_CONFIG` (external file) > packaged `src/tts/model_config.yaml`. Each provider keeps a `_BUILTIN_MODELS` fallback used when the file/entry is missing, so the library still works without config. Update models by editing the YAML — no code change. The rest of `ProviderCapabilities` (audio formats, byte limits, feature flags) stays in provider code. Google's Gemini-vs-Chirp engine routing is name-based (`_is_gemini_model`, matches `gemini*`), so config-added Gemini models route correctly.
- **Audit subcommand**: `tts audit` compares each provider's declared `capabilities.models` (now sourced from `model_config.yaml`) against `BaseTTSProvider.list_models()` (live API). Override `list_models()` in a subclass when the provider has a model-listing endpoint; the default returns `None` (Google's case). Use `--strict` to fail CI on drift, then reconcile by editing the YAML.
- **Dependency hygiene**: `uv.lock` is committed. `.github/dependabot.yml` (uv ecosystem, `lockfile-only`) opens weekly lockfile PRs grouped by minor+patch; `pyproject.toml` floors stay wide for consumers. CI (`.github/workflows/ci.yml`) runs ruff + pytest on 3.11/3.13 with `uv sync --locked`. Dependabot PRs auto-merge (squash) via the `automerge` job once all test legs pass — owner decision; don't ask before merging them. When a provider announces a new model, bump it in `model_config.yaml` (and each provider's `_BUILTIN_MODELS` fallback) in lockstep with the SDK upgrade.
- **`/refresh-models` skill**: `.claude/skills/refresh-models/` — finds newly released provider models (combines `tts audit` live signal with official-docs research), evaluates each candidate's capabilities/API against the provider code, and proposes config/code edits (applied only on confirmation). Run it when the model lists look stale.

## Researching provider models on the web

Learnings from `/refresh-models` runs; the skill has the procedure, this is what the docs are actually like.

- **A docs claim isn't settled until a live call confirms it.** Provider pages contradict each other (ElevenLabs' models page says `eleven_v4` is Text-to-Dialogue only, its `/v4` page and a live call show plain TTS works). To probe a model that isn't declared yet, `tts test` won't do: it validates against the config and can't send `previous_text`/`next_text`. Point `$TTSPY_MODEL_CONFIG` at a scratch YAML that declares the model and call `get_provider(...).generate_audio(...)` from a script.
- **Check which API a deprecation page covers.** Google's Gemini API deprecations page (`ai.google.dev/gemini-api/docs/deprecations`, now redirects to `aistudio.google.com`) covers the Gemini API, not Cloud TTS, which we use. Cloud TTS release notes lag (newest entry was 2025-12-30 in Nov 2026); the `gemini-tts` docs page is more current. New Gemini TTS models may ship on the Agent Platform API only (3.8 did), so they need code, not YAML.
- **OpenAI: the deprecations page is authoritative**; the changelog didn't mention the 2026 TTS deprecation. Use `developers.openai.com/api/docs/...`, never `platform.openai.com` (403).
- **The live list overstates TTS-readiness.** ElevenLabs' `can_do_text_to_speech` is true for agent/WebSocket-oriented models (`eleven_v4_turbo`, `eleven_v3_conversational`), and OpenAI lists deprecated models until shutdown. `tts audit` drift means "look", not "add".
- **Pages are long; fetchers read them partly.** ElevenLabs' models page (~60k chars) and changelog (~200k) get truncated or summarized, and summaries can be wrong. Ask the fetcher targeted questions with exact model ids, ask for verbatim quotes, and treat summary-only claims as unverified.
- **Grep the consumers before retiring or re-defaulting.** `grep -rn "<id>" ../movie2 ../Polyptych-media-creator --include='*.py' --include='*.yaml'` shows which ids are pinned explicitly (`script.yaml` `model:`, `audio-presets.yaml`).

## Conventions

- Models: Pydantic `BaseModel` for serializable data (`VoiceInfo`), `dataclass` for internal data (`TTSResult`, `ProviderCapabilities`).
- Tests use `unittest.mock` with `SimpleNamespace` for SDK object mocks. Shared fixtures in `conftest.py`.
- Provider API keys: resolved from constructor arg first, then environment variables (provider-specific names).
- CLI entry point: `tts` (defined in `pyproject.toml [project.scripts]`).

<!-- BACKLOG.MD GUIDELINES START -->
<!-- backlog.md-instructions-version: 1.52.0 -->
<CRITICAL_INSTRUCTION>

## Backlog.md Workflow

This project uses Backlog.md for task and project management.

**At the beginning of each conversation in this project, run `backlog instructions overview` before answering or taking action. Re-read it only if you have not read it yet in the current conversation.**

Use the overview to decide whether to search, read, create, or update Backlog tasks.

Before task lifecycle actions, read the matching detailed guide:
- `backlog instructions task-creation` before creating or splitting tasks
- `backlog instructions task-execution` before planning, changing status or assignee, adding a plan or implementation notes, or implementing task work
- `backlog instructions task-finalization` before checking acceptance criteria, writing final summaries, or moving tasks to terminal statuses

Use `backlog <command> --help` before running unfamiliar commands. Help shows options, fields, and examples.

Do not edit Backlog task, draft, document, decision, or milestone markdown files directly. Use the `backlog` CLI so metadata, relationships, and history stay consistent.

</CRITICAL_INSTRUCTION>
<!-- BACKLOG.MD GUIDELINES END -->
