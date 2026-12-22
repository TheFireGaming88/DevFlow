"""The file with the paired phones."""

from __future__ import annotations

import json
import os
import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest

from devflow.core.redaction import redact_text
from devflow.errors import NotFoundError
from devflow.mobile import devices
from devflow.mobile.crypto import b64
from devflow.mobile.devices import DeviceStore

KEY = bytes(range(32))


@pytest.fixture
def store(tmp_path: Path) -> DeviceStore:
    return DeviceStore(tmp_path / "mobile" / "devices.json")


def test_a_phone_is_kept_with_its_counters(store: DeviceStore) -> None:
    assert store.all() == [] and not store.path.exists()  # nothing is made before it is needed
    device = store.add(" Galaxy\nS24  Ultra\x00 ", "SM-S928B", KEY)
    assert device.name == "Galaxy S24 Ultra" and device.permissions == {
        "submit": True,
        "approve": True,
    }
    assert store.accept(device, 100) and not store.accept(device, 100)
    assert not store.accept(device, 99) and store.accept(device, 101)
    first = store.next_counter(device)
    device.sent = first + 10**6  # the clock was ahead once
    assert store.next_counter(device) == first + 10**6 + 1
    store.change(device.id, name="Phone", approve=False)
    again = DeviceStore(store.path).get(device.id)
    assert (again.key, again.name, again.received) == (KEY, "Phone", 101)
    assert again.sent == first + 10**6 + 1
    assert again.permissions == {"submit": True, "approve": False}
    assert again.up == device.up and again.seen_at
    store.remove(device.id)
    assert not store.accept(device, 200)
    with pytest.raises(NotFoundError):
        store.get(device.id)
    assert DeviceStore(store.path).all() == []
    assert [p.name for p in store.path.parent.iterdir()] == ["devices.json"]


def test_only_the_owner_reads_the_file_and_nobody_the_log(store: DeviceStore) -> None:
    device = store.add("", "x", KEY)
    assert device.name == "Android"
    if os.name == "posix":
        assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    for secret in (b64(KEY), device.up.topic, device.down.topic):
        assert secret not in redact_text(f"what {secret} is") and secret not in repr(device)
        assert secret not in json.dumps(device.public())
    assert repr(KEY) not in repr(device)


def test_messages_are_counted_by_day(store: DeviceStore, monkeypatch: pytest.MonkeyPatch) -> None:
    day = datetime(2026, 12, 22, 23, 59, tzinfo=UTC)
    monkeypatch.setattr(devices, "utcnow", lambda: day)
    store.count_message()
    store.count_message()
    assert store.used_today() == DeviceStore(store.path).used_today() == 2
    monkeypatch.setattr(devices, "utcnow", lambda: datetime(2026, 12, 23, tzinfo=UTC))
    assert store.used_today() == 0
    store.count_message()
    assert store.used_today() == 1


def test_a_broken_file_does_not_stop_devflow(store: DeviceStore) -> None:
    store.add("a", "b", KEY)
    store.path.write_text('{"devices": [{"id": 1}]}', encoding="utf-8")
    assert DeviceStore(store.path).all() == []
