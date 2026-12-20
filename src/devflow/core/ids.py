"""Time-sortable, prefixed identifiers.

Format: ``<prefix>_<26 chars>`` where the 26 characters are a ULID-style Crockford
base32 encoding of a 48-bit millisecond timestamp followed by 80 random bits. IDs
created later sort after earlier ones (to millisecond resolution), which keeps
listings naturally ordered without extra columns.
"""

from __future__ import annotations

import os
import re
import time

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_ID_RE = re.compile(r"^[a-z][a-z0-9]*_[0-9A-HJKMNP-TV-Z]{26}$")


def _encode(value: int, length: int) -> str:
    chars = []
    for _ in range(length):
        chars.append(_ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def new_id(prefix: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9]*", prefix):
        raise ValueError(f"invalid id prefix: {prefix!r}")
    millis = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    return f"{prefix}_{_encode(millis, 10)}{_encode(rand, 16)}"


def is_valid_id(value: str, prefix: str | None = None) -> bool:
    if not _ID_RE.match(value):
        return False
    return prefix is None or value.startswith(prefix + "_")
