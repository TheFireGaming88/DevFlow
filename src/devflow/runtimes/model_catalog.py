"""Claude Code model aliases and effort support.

Source: https://code.claude.com/docs/en/model-config (read 2026-12-20). Claude Code
falls back silently when an effort level is unsupported, so DevFlow validates the
combination itself before a run and checks the effective model afterwards.

The table is dated and deliberately small. A model DevFlow does not recognize is
allowed, but its effort support is reported as unknown instead of assumed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CATALOG_DATE = "2026-12-20"
CATALOG_SOURCE = "https://code.claude.com/docs/en/model-config"

# "All current models support text and image input, text output, ..." per
# https://platform.claude.com/docs/en/about-claude/models/overview (read 2026-12-21).
# Audio and video input and image or audio output are not listed for any model.
CLAUDE_MODALITIES: dict[str, bool] = {
    "image_input": True,
    "audio_input": False,
    "video_input": False,
    "image_output": False,
    "audio_output": False,
}

EFFORT_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max")
_FULL = EFFORT_LEVELS
_NO_XHIGH = ("low", "medium", "high", "max")

# (family, version) -> supported effort levels.
_EFFORT_BY_MODEL: dict[tuple[str, str], tuple[str, ...]] = {
    ("fable", "5.2"): _FULL,
    ("opus", "5.5"): _FULL,
    ("sonnet", "5.5"): _FULL,
    ("haiku", "5.5"): _FULL,
    ("opus", "5"): _FULL,
    ("sonnet", "5"): _FULL,
    ("opus", "4.8"): _FULL,
    ("opus", "4.7"): _FULL,
    ("opus", "4.6"): _NO_XHIGH,
    ("sonnet", "4.6"): _NO_XHIGH,
}

# Aliases accepted by `claude --model`. Every alias currently resolves to a model in
# the full-effort group above; the effective model is still checked after each run.
ALIASES: dict[str, str] = {
    "default": "the account's default model",
    "best": "the most capable available model",
    "fable": "latest Fable model",
    "opus": "latest Opus model",
    "sonnet": "latest Sonnet model",
    "haiku": "latest Haiku model",
    "sonnet[1m]": "latest Sonnet model with a 1M-token context window",
    "opus[1m]": "latest Opus model with a 1M-token context window",
    "opusplan": "Opus while planning, Sonnet while executing",
}
_ALIAS_FAMILY = {
    "fable": "fable",
    "opus": "opus",
    "sonnet": "sonnet",
    "haiku": "haiku",
    "sonnet[1m]": "sonnet",
    "opus[1m]": "opus",
}

_MODEL_ID = re.compile(
    r"^claude-(?P<family>[a-z]+)-(?P<major>\d+)(?:-(?P<minor>\d{1,2}))?(?:-\d{8})?$"
)


@dataclass(frozen=True)
class ModelInfo:
    requested: str
    is_alias: bool
    family: str | None
    version: str | None
    # None means DevFlow does not know which effort levels this model supports.
    effort_levels: tuple[str, ...] | None


def _strip_context_suffix(model: str) -> str:
    return model[: -len("[1m]")] if model.endswith("[1m]") else model


def parse_model_id(model: str) -> tuple[str, str] | None:
    """Return (family, version) for a full Claude model id, or None."""
    match = _MODEL_ID.match(_strip_context_suffix(model.strip().lower()))
    if not match:
        return None
    version = match["major"] if match["minor"] is None else f"{match['major']}.{match['minor']}"
    return match["family"], version


def lookup(model: str) -> ModelInfo:
    name = model.strip()
    lowered = name.lower()
    if lowered in ALIASES:
        return ModelInfo(name, True, _ALIAS_FAMILY.get(lowered), None, _FULL)
    parsed = parse_model_id(lowered)
    if parsed is None:
        return ModelInfo(name, False, None, None, None)
    family, version = parsed
    return ModelInfo(name, False, family, version, _EFFORT_BY_MODEL.get((family, version)))


def fell_back(fallbacks: list[str], effective: list[str]) -> bool:
    """Whether every reported model is one of the configured fallback models."""
    if not fallbacks or not effective:
        return False
    return all(any(model_matches(f, m) is True for f in fallbacks) for m in effective)


def model_matches(requested: str, effective: str) -> bool | None:
    """Whether an effective model satisfies the request; None when it cannot be judged."""
    info = lookup(requested)
    effective_parsed = parse_model_id(effective)
    if info.is_alias:
        if info.family is None:
            return None
        return effective_parsed is not None and effective_parsed[0] == info.family
    if info.family is None:
        return _strip_context_suffix(requested.lower()) == _strip_context_suffix(effective.lower())
    return effective_parsed == (info.family, info.version)
