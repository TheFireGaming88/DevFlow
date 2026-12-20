"""Secret redaction for logs, persisted events, and reports (spec 9.2, 9.3).

Redaction is applied before anything is written to a log file or the database.
It combines pattern rules for well-known credential shapes with exact-value rules
for secrets DevFlow itself loaded (registered at load time).
"""

from __future__ import annotations

import re
import threading
from collections.abc import Iterable, Mapping
from typing import Any

REDACTED = "[REDACTED]"

_PATTERNS: list[re.Pattern[str]] = [
    # Anthropic keys and OAuth tokens (sk-ant-api03-..., sk-ant-oat01-..., sk-ant-admin...)
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"),
    # Generic OpenAI-style / provider secret keys
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    # GitHub tokens
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}"),
    # Bearer authorization values
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/\-]{12,}=*"),
    # key=value / key: value for secret-looking keys
    re.compile(
        r"(?i)\b([A-Z0-9_\-]*(?:api[_-]?key|secret|token|password|passwd|auth)[A-Z0-9_\-]*"
        r"\s*[=:]\s*)(['\"]?)[^\s'\",;]{6,}"
    ),
    # Credentials embedded in URLs (https://user:token@host/...)
    re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://)[^\s/@]+(?=@)"),
    # Private key blocks
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]

_SECRET_KEY_NAMES = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|authorization|cookie|credential)"
)
# Descriptive fields whose names merely mention a secret kind, e.g. Claude Code's
# ``apiKeySource`` ("none") or a ``token_ref`` ("env:NAME"). Their values are still
# scanned by the pattern-based redaction.
_METADATA_KEY_NAMES = re.compile(r"(?i)(source|_ref|ref|type|count|status|method|provider)$")

_lock = threading.Lock()
_registered: set[str] = set()


def register_secret(value: str | None) -> None:
    """Register an exact secret value so it is always redacted. Short values are ignored."""
    if value and len(value) >= 6:
        with _lock:
            _registered.add(value)


def clear_registered_secrets() -> None:
    with _lock:
        _registered.clear()


def redact_text(text: str) -> str:
    if not text:
        return text
    with _lock:
        values = sorted(_registered, key=len, reverse=True)
    for value in values:
        text = text.replace(value, REDACTED)
    for pattern in _PATTERNS:
        if pattern.groups >= 2:
            text = pattern.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
        elif pattern.groups == 1:
            text = pattern.sub(lambda m: f"{m.group(1)}{REDACTED}", text)
        else:
            text = pattern.sub(REDACTED, text)
    return text


def redact(value: Any) -> Any:
    """Recursively redact strings inside JSON-like structures.

    Values stored under secret-looking keys are replaced entirely.
    """
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        out: dict[Any, Any] = {}
        for key, item in value.items():
            if (
                isinstance(key, str)
                and _SECRET_KEY_NAMES.search(key)
                and not _METADATA_KEY_NAMES.search(key)
                and isinstance(item, str)
            ):
                out[key] = REDACTED if item else item
            else:
                out[key] = redact(item)
        return out
    if isinstance(value, list | tuple):
        return [redact(item) for item in value]
    return value


def contains_secret(text: str) -> bool:
    return redact_text(text) != text


def redact_all(values: Iterable[str]) -> list[str]:
    return [redact_text(v) for v in values]
