"""Secret references.

Configuration never contains secret values. It contains references:

* ``env:NAME`` reads the environment variable ``NAME``.
* ``keyring:SERVICE/USERNAME`` reads the OS credential store through the optional
  ``keyring`` package (``pip install devflow[keyring]``).

Resolved values are registered with the redactor so they never reach logs or the
database. DevFlow never reads or stores Claude account credentials; this module is
for credentials the user explicitly configures for DevFlow (for example a cloud
scheduled-task trigger token).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devflow.core.redaction import register_secret
from devflow.errors import ConfigError, ValidationError

# In an MCP definition ``${DEVFLOW_SECRET_NAME}`` stands for a value kept by
# SecretStore: the project's .mcp.json, which is usually shared, never holds it.
PLACEHOLDER = re.compile(r"\$\{DEVFLOW_SECRET_([A-Z0-9_]+)\}")
KEYRING_SERVICE = "devflow"
SECRETS_FILE = "secrets.json"
_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,63}")


@dataclass(frozen=True)
class SecretRef:
    scheme: str
    name: str

    @classmethod
    def parse(cls, ref: str) -> SecretRef:
        scheme, sep, name = ref.partition(":")
        if not sep or not name or scheme not in {"env", "keyring"}:
            raise ConfigError(
                f"invalid secret reference {ref!r}: use 'env:NAME' or 'keyring:SERVICE/USER'"
            )
        if scheme == "keyring" and "/" not in name:
            raise ConfigError(f"invalid keyring reference {ref!r}: use 'keyring:SERVICE/USER'")
        return cls(scheme, name)

    def describe(self) -> str:
        if self.scheme == "env":
            return f"environment variable {self.name}"
        service, _, user = self.name.partition("/")
        return f"OS keyring entry service={service} user={user}"


def resolve_secret(ref: str, env: Mapping[str, str] | None = None) -> str | None:
    """Return the secret value, or ``None`` when the reference points at nothing."""
    parsed = SecretRef.parse(ref)
    value: str | None
    if parsed.scheme == "env":
        env = os.environ if env is None else env
        value = env.get(parsed.name) or None
    else:
        try:
            import keyring
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise ConfigError(
                "a keyring: secret reference requires the optional 'keyring' package "
                "(pip install 'devflow[keyring]')"
            ) from exc
        service, _, user = parsed.name.partition("/")
        value = keyring.get_password(service, user)
    register_secret(value)
    return value


class SecretStore:
    """Values the user gives DevFlow for MCP servers, such as Maya's access token.

    They go to the operating system's credential store when the optional ``keyring``
    package has one, else to a file in the DevFlow home that only the user can read.
    """

    def __init__(self, home: Path) -> None:
        self.path = home / SECRETS_FILE

    @property
    def where(self) -> str:
        """Where a new value would go."""
        return "the system's credential store" if _keyring() is not None else str(self.path)

    @staticmethod
    def placeholder(name: str) -> str:
        return "${DEVFLOW_SECRET_" + name + "}"

    def set(self, name: str, value: str) -> str:
        """Store a value; returns where it went, in words."""
        if not _NAME.fullmatch(name):
            raise ValidationError("a secret's name uses A-Z, 0-9 and _, starting with a letter")
        value = value.strip()
        if not value or "\n" in value:
            raise ValidationError("the secret is empty or has more than one line")
        register_secret(value)
        ring = _keyring()
        if ring is not None:
            try:
                ring.set_password(KEYRING_SERVICE, self._entry(name), value)
                self._write({k: v for k, v in self._read().items() if k != name})
                return "the system's credential store"
            except Exception:  # any backend error means: use the file instead
                pass
        self._write({**self._read(), name: value})
        return str(self.path)

    def get(self, name: str) -> str | None:
        value = self._read().get(name)
        if value is None:
            ring = _keyring()
            if ring is not None:
                try:
                    value = ring.get_password(KEYRING_SERVICE, self._entry(name))
                except Exception:  # a locked or broken backend holds nothing for us
                    value = None
        register_secret(value)
        return value

    def fill(self, definition: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        """The definition with its placeholders replaced, and the names not stored."""
        missing: list[str] = []

        def walk(value: Any) -> Any:
            if isinstance(value, str):
                return PLACEHOLDER.sub(replace, value)
            if isinstance(value, list):
                return [walk(v) for v in value]
            if isinstance(value, dict):
                return {k: walk(v) for k, v in value.items()}
            return value

        def replace(match: re.Match[str]) -> str:
            found = self.get(match[1])
            if found is None:
                missing.append(match[1])
                return match[0]
            return found

        return walk(definition), missing

    def _entry(self, name: str) -> str:
        # Two DevFlow homes on one computer keep separate values.
        return f"{self.path.parent}:{name}"

    def _read(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}

    def _write(self, data: dict[str, str]) -> None:
        if not data:
            self.path.unlink(missing_ok=True)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # mkstemp creates the file readable by this user only.
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix="secrets-")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, self.path)


def _keyring() -> Any:
    try:
        import keyring
        from keyring.backends import fail
    except ImportError:
        return None
    ring = keyring.get_keyring()
    return None if isinstance(ring, fail.Keyring) else ring
