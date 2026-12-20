"""Runtime registry: builds the adapters described by the user's settings."""

from __future__ import annotations

from collections.abc import Mapping

from devflow.config.settings import Settings
from devflow.errors import NotFoundError
from devflow.runtimes.base import RuntimeAdapter, RuntimeStatus
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.claude_routine import ClaudeRoutineAdapter


class RuntimeRegistry:
    def __init__(self, adapters: list[RuntimeAdapter]) -> None:
        self._adapters = {a.name: a for a in adapters}

    @classmethod
    def from_settings(
        cls, settings: Settings, env: Mapping[str, str] | None = None
    ) -> RuntimeRegistry:
        adapters: list[RuntimeAdapter] = [ClaudeCliAdapter(settings.claude_cli, base_env=env)]
        adapters.extend(ClaudeRoutineAdapter(p) for p in settings.routines)
        return cls(adapters)

    def names(self) -> list[str]:
        return list(self._adapters)

    def get(self, name: str) -> RuntimeAdapter:
        try:
            return self._adapters[name]
        except KeyError:
            known = ", ".join(self._adapters) or "none"
            raise NotFoundError(f"runtime {name!r} not configured (available: {known})") from None

    def statuses(self, *, refresh: bool = False) -> list[RuntimeStatus]:
        return [a.describe(refresh=refresh) for a in self._adapters.values()]
