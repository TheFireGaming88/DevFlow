"""Pairing codes, keys and envelopes of the phone link (docs/mobile-protocol.md)."""

from __future__ import annotations

import base64
import json
import secrets
import zlib
from dataclasses import dataclass, field
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SALT = b"devflow-mobile-v1"
VERSION = "1."
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 20
KEY_BYTES = 32
NONCE_BYTES = 12
MAX_JSON_BYTES = 4 * 1024 * 1024


class BadEnvelope(ValueError):
    """Not made with this key, changed on the way, or not a message."""


def derive(secret: bytes, info: str, length: int) -> bytes:
    kdf = HKDF(algorithm=SHA256(), length=length, salt=SALT, info=info.encode())
    return kdf.derive(secret)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unb64(text: str) -> bytes:
    """Raises ValueError for anything that is not base64url without padding."""
    data = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    if b64(data) != text:
        raise ValueError("not base64url")
    return data


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def in_groups(code: str) -> str:
    return " ".join(code[i : i + 4] for i in range(0, len(code), 4))


@dataclass(frozen=True)
class Channel:
    """One direction: its topic on the relay and the key of what is sent there."""

    topic: str = field(repr=False)
    key: bytes = field(repr=False)

    def seal(self, message: dict[str, Any], *, nonce: bytes | None = None) -> str:
        nonce = nonce or secrets.token_bytes(NONCE_BYTES)
        plain = zlib.compress(json.dumps(message, ensure_ascii=False).encode())
        return VERSION + b64(nonce + AESGCM(self.key).encrypt(nonce, plain, self._aad()))

    def open(self, envelope: str) -> dict[str, Any]:
        """The message, with ``id``, ``n``, ``t`` and ``type`` checked for their kind."""
        try:
            if not envelope.startswith(VERSION):
                raise BadEnvelope("another version")
            sealed = unb64(envelope[len(VERSION) :])
            plain = AESGCM(self.key).decrypt(
                sealed[:NONCE_BYTES], sealed[NONCE_BYTES:], self._aad()
            )
            inflate = zlib.decompressobj()
            text = inflate.decompress(plain, MAX_JSON_BYTES + 1)
            if len(text) > MAX_JSON_BYTES or not inflate.eof:
                raise BadEnvelope("too big, or cut")
            message = json.loads(text)
        except (InvalidTag, zlib.error, ValueError, RecursionError) as exc:
            raise BadEnvelope(str(exc)) from exc
        kinds = {"id": str, "n": int, "t": int, "type": str}
        if not isinstance(message, dict) or any(
            type(message.get(name)) is not kind for name, kind in kinds.items()
        ):
            raise BadEnvelope("not a message")
        return message

    def _aad(self) -> bytes:
        return b"devflow1|" + self.topic.encode()


def _channel(secret: bytes, prefix: str, topic: str, key: str) -> Channel:
    return Channel(prefix + derive(secret, topic, 16).hex(), derive(secret, key, 32))


def pairing_channel(code: str) -> Channel:
    return _channel(code.encode("ascii"), "dfp", "pair-topic", "pair-key")


def up_channel(device_key: bytes) -> Channel:
    """Phone to PC."""
    return _channel(device_key, "dfu", "topic-up", "key-up")


def down_channel(device_key: bytes) -> Channel:
    """PC to phone."""
    return _channel(device_key, "dfd", "topic-down", "key-down")
