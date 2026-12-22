"""The paired phones, in one file of the DevFlow home.

Not in the database: DevFlow must read a device's key to talk to it, so a hash would not
do, and the database is what gets copied, exported and searched. The file is readable by
its owner only.
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow.core.clock import utcnow, utcnow_iso
from devflow.core.logging_setup import get_logger
from devflow.core.redaction import register_secret
from devflow.errors import NotFoundError
from devflow.mobile.crypto import Channel, b64, down_channel, unb64, up_channel

log = get_logger("mobile")

MAX_NAME = 60


def clean_name(text: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())[:MAX_NAME]


@dataclass
class Device:
    id: str
    name: str
    model: str
    key: bytes = field(repr=False)
    submit: bool = True
    approve: bool = True
    created_at: str = field(default_factory=utcnow_iso)
    seen_at: str | None = None
    received: int = 0  # the highest counter accepted from the phone
    sent: int = 0  # the last counter used towards it
    up: Channel = field(init=False)
    down: Channel = field(init=False)

    def __post_init__(self) -> None:
        self.up, self.down = up_channel(self.key), down_channel(self.key)
        for secret in (b64(self.key), self.up.topic, self.down.topic):
            register_secret(secret)

    @property
    def permissions(self) -> dict[str, bool]:
        return {"submit": self.submit, "approve": self.approve}

    def public(self) -> dict[str, Any]:
        """What the page may know."""
        return {
            "id": self.id,
            "name": self.name,
            "model": self.model,
            "permissions": self.permissions,
            "created_at": self.created_at,
            "seen_at": self.seen_at,
        }

    def stored(self) -> dict[str, Any]:
        counters = {"received": self.received, "sent": self.sent}
        return {**self.public(), **counters, "key": b64(self.key)}


def _device(stored: dict[str, Any]) -> Device:
    fields = {name: value for name, value in stored.items() if name != "permissions"}
    return Device(**{**fields, **stored["permissions"], "key": unb64(stored["key"])})


class DeviceStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._devices: dict[str, Device] = {}
        self._day, self._messages = "", 0  # what went to the relay on that day (UTC)
        self.load()

    def load(self) -> None:
        with self._lock:
            self._devices = {}
            try:
                data = json.loads(self.path.read_text("utf-8"))
                self._devices = {d["id"]: _device(d) for d in data["devices"]}
                self._day, self._messages = str(data["day"]), int(data["messages"])
            except FileNotFoundError:
                pass
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                log.exception("the list of paired phones cannot be read; pair them again")

    def all(self) -> list[Device]:
        with self._lock:
            return list(self._devices.values())

    def get(self, device_id: str) -> Device:
        with self._lock:
            if device_id not in self._devices:
                raise NotFoundError(f"phone {device_id} not found")
            return self._devices[device_id]

    def add(self, name: str, model: str, key: bytes) -> Device:
        with self._lock:
            device = Device(
                id=f"dev_{secrets.token_hex(6)}",
                name=clean_name(name) or "Android",
                model=clean_name(model),
                key=key,
                seen_at=utcnow_iso(),
            )
            self._devices[device.id] = device
            self._save()
            return device

    def change(
        self,
        device_id: str,
        *,
        name: str | None = None,
        submit: bool | None = None,
        approve: bool | None = None,
    ) -> Device:
        with self._lock:
            device = self.get(device_id)
            device.name = clean_name(name or "") or device.name
            device.submit = device.submit if submit is None else submit
            device.approve = device.approve if approve is None else approve
            self._save()
            return device

    def remove(self, device_id: str) -> None:
        with self._lock:
            self.get(device_id)
            del self._devices[device_id]
            self._save()

    def accept(self, device: Device, counter: int) -> bool:
        """Remember a message's counter; False for one that is not above the last (a replay)."""
        with self._lock:
            if counter <= device.received or device.id not in self._devices:
                return False
            device.received, device.seen_at = counter, utcnow_iso()
            self._save()
            return True

    def next_counter(self, device: Device) -> int:
        with self._lock:
            device.sent = max(device.sent + 1, int(time.time() * 1000))
            self._save()
            return device.sent

    # The relay counts per UTC day, and a restart of DevFlow does not start a new one.

    def count_message(self) -> None:
        with self._lock:
            self._messages = self.used_today() + 1
            self._day = utcnow().date().isoformat()
            self._save()

    def used_today(self) -> int:
        with self._lock:
            return self._messages if self._day == utcnow().date().isoformat() else 0

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # mkstemp creates the file readable by this user only.
        fd, part = tempfile.mkstemp(dir=self.path.parent, prefix="devices-")
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            devices = [d.stored() for d in self._devices.values()]
            json.dump({"devices": devices, "day": self._day, "messages": self._messages}, file)
        for wait in (0.05, 0.2, 0.5, None):
            try:
                os.replace(part, self.path)
                return
            except PermissionError:  # Windows: a virus scanner has the old file open
                if wait is None:
                    os.unlink(part)
                    raise
                time.sleep(wait)
