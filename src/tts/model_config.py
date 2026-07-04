"""Per-provider model configuration loaded from ``model_config.yaml``.

Lets each provider's valid model list and default be updated without editing
code (the "models are a few months old" problem). Only the model list and
default are configured here; other capability fields stay in the provider code
because they track the SDK/API surface, not the model catalog.

Resolution order: ``$TTSPY_MODEL_CONFIG`` (external file) > the packaged
``model_config.yaml`` beside this module. A missing file, missing provider
entry, or missing key all degrade to the caller-supplied built-in fallback, so
a partial config — or no config at all — is always safe.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

#: Env var pointing at an external config file that overrides the packaged one.
ENV_VAR = "TTSPY_MODEL_CONFIG"

_PACKAGED_CONFIG = Path(__file__).parent / "model_config.yaml"


@dataclass(frozen=True)
class ProviderModels:
    """The configurable slice of a provider's capabilities."""

    models: list[str]
    default_model: str


def _config_path() -> Path:
    override = os.environ.get(ENV_VAR)
    return Path(override) if override else _PACKAGED_CONFIG


@lru_cache(maxsize=None)
def _load_providers(path: str) -> dict:
    """Parse ``providers`` from the YAML at ``path`` (cached per path).

    Returns an empty mapping if the file is absent or malformed, so the caller
    always falls back to built-ins rather than raising.
    """
    p = Path(path)
    if not p.exists():
        return {}
    try:
        raw = yaml.safe_load(p.read_text()) or {}
    except yaml.YAMLError:
        return {}
    providers = raw.get("providers")
    return providers if isinstance(providers, dict) else {}


def reset_cache() -> None:
    """Clear the parsed-config cache. Primarily for tests that swap the file."""
    _load_providers.cache_clear()


def provider_models(name: str, fallback: ProviderModels) -> ProviderModels:
    """Return the configured models/default for provider ``name``.

    Args:
        name: Provider key (e.g. ``"openai"``, ``"elevenlabs"``, ``"google"``).
        fallback: Built-in values used for any part the config omits.

    Returns:
        A :class:`ProviderModels`; each field comes from the config when present
        and non-empty, otherwise from ``fallback``.
    """
    entry = _load_providers(str(_config_path())).get(name) or {}
    models = entry.get("models") or fallback.models
    default = entry.get("default_model") or fallback.default_model
    return ProviderModels(models=list(models), default_model=default)
