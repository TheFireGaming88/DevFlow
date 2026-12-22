"""A phone written from docs/mobile-protocol.md, sharing no code with src/devflow/mobile."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import urllib.request
import zlib
from typing import Any
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from tests.fakes.fake_ntfy import FakeNtfy


def hkdf(ikm: bytes, info: str, n: int) -> bytes:
    """RFC 5869 with SHA-256."""
    prk = hmac.new(b"devflow-mobile-v1", ikm, hashlib.sha256).digest()
    out = block = b""
    for i in range(1, n // 32 + 2):
        block = hmac.new(prk, block + info.encode() + bytes([i]), hashlib.sha256).digest()
        out += block
    return out[:n]


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def seal(key: bytes, topic: str, message: dict[str, Any]) -> str:
    nonce = secrets.token_bytes(12)
    plain = zlib.compress(json.dumps(message).encode())
    return "1." + b64(nonce + AESGCM(key).encrypt(nonce, plain, f"devflow1|{topic}".encode()))


def unseal(key: bytes, topic: str, envelope: str) -> dict[str, Any]:
    assert envelope.startswith("1.") and "=" not in envelope
    data = base64.urlsafe_b64decode(envelope[2:] + "==")
    plain = AESGCM(key).decrypt(data[:12], data[12:], f"devflow1|{topic}".encode())
    return dict(json.loads(zlib.decompress(plain)))


def pairing_from(link: str) -> tuple[str, str]:
    """The code and the relay of a QR code's text, or of the code as the user types it."""
    if not link.startswith("devflow://"):
        return re.sub(r"[\s-]", "", link).upper(), ""
    query = parse_qs(urlsplit(link).query)
    assert query["v"] == ["1"]
    return query["c"][0], query["r"][0]


class FakePhone:
    def __init__(self, ntfy: FakeNtfy, name: str = "Galaxy S24 Ultra") -> None:
        self.ntfy, self.name = ntfy, name
        self.key = secrets.token_bytes(32)
        self.up = "dfu" + hkdf(self.key, "topic-up", 16).hex()
        self.down = "dfd" + hkdf(self.key, "topic-down", 16).hex()
        self.up_key = hkdf(self.key, "key-up", 32)
        self.down_key = hkdf(self.key, "key-down", 32)
        self.n = 0  # sent
        self.seen = 0  # the highest counter received
        self.place = 0  # in the server's messages
        self.inbox: list[dict[str, Any]] = []

    # --- sending ---

    def post(self, topic: str, envelope: str) -> None:
        request = urllib.request.Request(
            f"{self.ntfy.url}/{topic}", data=envelope.encode(), headers={"Firebase": "no"}
        )
        urllib.request.urlopen(request, timeout=10).close()

    def message(self, kind: str, **fields: Any) -> dict[str, Any]:
        now = int(time.time() * 1000)
        self.n = max(self.n + 1, now)
        return {"id": secrets.token_hex(8), "n": self.n, "t": now, "type": kind, **fields}

    def send(self, kind: str, **fields: Any) -> dict[str, Any]:
        message = self.message(kind, **fields)
        self.post(self.up, seal(self.up_key, self.up, message))
        return message

    def ask(self, kind: str, **fields: Any) -> dict[str, Any]:
        """Send a request and wait for its one answer."""
        sent = self.send(kind, **fields)
        return self.wait("reply", re=sent["id"])

    def data(self, kind: str, **fields: Any) -> dict[str, Any]:
        reply = self.ask(kind, **fields)
        assert reply["ok"] is True, reply
        return dict(reply["data"])

    def pair(self, link: str) -> dict[str, Any]:
        self.send_pair(link)
        return self.wait("paired")

    def send_pair(self, link: str, **changes: Any) -> None:
        code, relay = pairing_from(link)
        assert relay in ("", self.ntfy.url)
        topic = "dfp" + hkdf(code.encode(), "pair-topic", 16).hex()
        fields = {"device_key": b64(self.key), "name": self.name, "model": "SM-S928B", **changes}
        self.post(
            topic, seal(hkdf(code.encode(), "pair-key", 32), topic, self.message("pair", **fields))
        )

    # --- receiving ---

    def read(self) -> list[dict[str, Any]]:
        """Everything received so far. Counters only ever go up."""
        messages = self.ntfy.messages
        while self.place < len(messages):
            event = messages[self.place]
            self.place += 1
            if event["topic"] != self.down:
                continue
            message = unseal(self.down_key, self.down, self.ntfy.body(event))
            assert message["n"] > self.seen and re.fullmatch(r"[0-9a-f]{16}", message["id"])
            self.seen = message["n"]
            self.inbox.append(message)
        return self.inbox

    def wait(self, type_: str, **fields: Any) -> dict[str, Any]:
        """The next message like this, taken from the inbox."""

        def found() -> dict[str, Any] | None:
            for message in self.read():
                if message["type"] == type_ and all(message.get(k) == v for k, v in fields.items()):
                    self.inbox.remove(message)
                    return message
            return None

        return dict(self.ntfy.until(found))

    def got(self, kind: str) -> list[dict[str, Any]]:
        return [m for m in self.read() if m["type"] == kind]
