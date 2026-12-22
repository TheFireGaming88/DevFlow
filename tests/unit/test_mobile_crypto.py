"""Keys, codes and envelopes of the phone link against a second reading of the protocol."""

from __future__ import annotations

import json
import re
import zlib
from typing import Any

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from devflow.mobile import crypto
from tests.conftest import FIXTURES
from tests.fakes import fake_phone

VECTORS = FIXTURES / "mobile_vectors.json"
KEY = bytes(range(32))
MESSAGE = {"id": "00112233445566aa", "n": 7, "t": 1_780_000_000_000, "type": "hello"}


def test_topics_and_keys_are_those_of_the_page() -> None:
    code = "0123456789ABCDEFGHJK"
    pairing = crypto.pairing_channel(code)
    assert pairing.topic == "dfp" + fake_phone.hkdf(code.encode(), "pair-topic", 16).hex()
    assert pairing.key == fake_phone.hkdf(code.encode(), "pair-key", 32)
    up, down = crypto.up_channel(KEY), crypto.down_channel(KEY)
    assert up.topic == "dfu" + fake_phone.hkdf(KEY, "topic-up", 16).hex()
    assert down.topic == "dfd" + fake_phone.hkdf(KEY, "topic-down", 16).hex()
    assert (up.key, down.key) == tuple(fake_phone.hkdf(KEY, f"key-{d}", 32) for d in ("up", "down"))
    assert all(re.fullmatch(r"df[pud][0-9a-f]{32}", c.topic) for c in (pairing, up, down))
    shown = f"{up!r} {pairing!r}"
    assert up.topic not in shown and "key" not in shown


def test_codes_are_random_and_easy_to_read() -> None:
    codes = {crypto.new_code() for _ in range(50)}
    assert len(codes) == 50
    assert all(re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{20}", c) for c in codes)
    assert crypto.in_groups("0123456789ABCDEFGHJK") == "0123 4567 89AB CDEF GHJK"


def test_envelopes_go_both_ways() -> None:
    up = crypto.up_channel(KEY)
    message = {**MESSAGE, "text": "Perché no? 漢字"}
    assert fake_phone.unseal(up.key, up.topic, up.seal(message)) == message
    assert up.open(fake_phone.seal(up.key, up.topic, message)) == message
    assert up.seal(message) != up.seal(message)  # a new nonce each time


def _sealed(plain: bytes) -> str:
    channel = crypto.up_channel(KEY)
    nonce = bytes(12)
    aad = f"devflow1|{channel.topic}".encode()
    return "1." + crypto.b64(nonce + AESGCM(channel.key).encrypt(nonce, plain, aad))


def test_what_is_not_a_message_of_this_key_is_refused() -> None:
    up = crypto.up_channel(KEY)
    good = up.seal(MESSAGE)
    middle = len(good) // 2
    changed = good[:middle] + ("A" if good[middle] != "A" else "B") + good[middle + 1 :]
    others: list[dict[str, Any]] = [
        {k: v for k, v in MESSAGE.items() if k != "n"},
        {**MESSAGE, "n": True},
        {**MESSAGE, "t": "1"},
    ]
    for envelope in [
        changed,
        good[:-4],
        good.replace("1.", "2.", 1),
        good + "=",
        "",
        "1.",
        "1.????",
        crypto.down_channel(KEY).seal(MESSAGE),  # the other direction
        crypto.up_channel(bytes(32)).seal(MESSAGE),
        _sealed(b"not zlib"),
        _sealed(zlib.compress(b"[1]")),
        _sealed(zlib.compress(json.dumps(MESSAGE).encode())[:-3]),
        _sealed(zlib.compress(b" " * (crypto.MAX_JSON_BYTES + 1))),  # small, but not inside
        *(_sealed(zlib.compress(json.dumps(other).encode())) for other in others),
    ]:
        with pytest.raises(crypto.BadEnvelope):
            up.open(envelope)


@pytest.mark.skipif(not VECTORS.exists(), reason="the Android side adds this file")
def test_the_vectors_shared_with_the_android_app() -> None:
    v = json.loads(VECTORS.read_text("utf-8"))
    key = bytes.fromhex(v["device_key"])
    assert crypto.b64(key) == v["device_key_b64"] and crypto.unb64(v["device_key_b64"]) == key
    assert fake_phone.pairing_from(v["qr"]) == (v["code"], v["relay"])
    for name, channel in {
        "pair": crypto.pairing_channel(v["code"]),
        "up": crypto.up_channel(key),
        "down": crypto.down_channel(key),
    }.items():
        assert (channel.topic, channel.key.hex()) == (v[f"{name}_topic"], v[f"{name}_key"])
    for sealed in v["envelopes"].values():
        channel = crypto.Channel(sealed["topic"], bytes.fromhex(sealed["key"]))
        assert channel.open(sealed["envelope"]) == json.loads(sealed["json"])
    for refused in v["refused"]:
        channel = crypto.Channel(refused["topic"], bytes.fromhex(refused["key"]))
        with pytest.raises(crypto.BadEnvelope):
            channel.open(refused["envelope"])
