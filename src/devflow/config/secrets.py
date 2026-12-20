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

import os
from collections.abc import Mapping
from dataclasses import dataclass

from devflow.core.redaction import register_secret
from devflow.errors import ConfigError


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
