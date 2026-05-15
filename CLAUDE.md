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
just coverage    # uv run pytest --cov=src/tts --cov-report=term --cov-report=html tests/
```

## Architecture Notes

- **Adapter pattern**: TTSClient adapts parameters based on each provider's `ProviderCapabilities` (e.g., only passes `prosody_context` to ElevenLabs; `voice_prompt` to Gemini and OpenAI — OpenAI's provider maps the prompt to its `instructions` parameter internally).
- **Registry pattern**: Providers registered in `providers/__init__.py`. Add new providers there.
- **Lazy initialization**: Provider SDK clients are created on first use and cached.
- **Text pipeline**: markdown stripping -> speech normalization -> chunking (greedy paragraph accumulation with sentence-level fallback).
- **Usage logging**: Thread-safe JSONL logging in `TTSClient`.
- **Audit subcommand**: `tts audit` compares each provider's declared `capabilities.models` against `BaseTTSProvider.list_models()` (live API). Override `list_models()` in a subclass when the provider has a model-listing endpoint; the default returns `None` (Google's case). Use `--strict` to fail CI on drift.
- **Dependency hygiene**: `.github/dependabot.yml` opens weekly PRs grouped by minor+patch to keep SDKs current. Provider model lists live in `capabilities.models`; bump them in lockstep with SDK upgrades when a provider announces a new model.

## Conventions

- Models: Pydantic `BaseModel` for serializable data (`VoiceInfo`), `dataclass` for internal data (`TTSResult`, `ProviderCapabilities`).
- Tests use `unittest.mock` with `SimpleNamespace` for SDK object mocks. Shared fixtures in `conftest.py`.
- Provider API keys: resolved from constructor arg first, then environment variables (provider-specific names).
- CLI entry point: `tts` (defined in `pyproject.toml [project.scripts]`).
