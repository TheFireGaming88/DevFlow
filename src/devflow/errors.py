"""DevFlow error hierarchy.

Every error raised deliberately by DevFlow derives from :class:`DevFlowError` so the
CLI and web layers can present a concise message instead of a traceback. Messages
must never contain secrets; callers pass already-redacted text.
"""

from __future__ import annotations

from pathlib import Path


class DevFlowError(Exception):
    """Base class for expected, user-presentable DevFlow failures."""

    exit_code = 1


class ConfigError(DevFlowError):
    """Configuration is missing, malformed, or inconsistent."""

    exit_code = 2


class StorageError(DevFlowError):
    """The persistent store cannot be opened, migrated, or written."""

    exit_code = 3


class MigrationError(StorageError):
    """The data could not be updated to this version; ``backup`` is the copy from before."""

    def __init__(self, reason: str, backup: Path) -> None:
        super().__init__(
            f"DevFlow could not update its data to this version ({reason}). Nothing is lost: "
            f"a copy of the data from before the update is in {backup}"
        )
        self.reason = reason
        self.backup = backup


class NotFoundError(DevFlowError):
    """A requested record does not exist."""

    exit_code = 4


class InvalidTransitionError(DevFlowError):
    """A lifecycle transition is not allowed by the state machine."""

    exit_code = 5


class ValidationError(DevFlowError):
    """Input failed DevFlow's own validation (distinct from pydantic's)."""

    exit_code = 6


class PolicyError(DevFlowError):
    """An action is blocked by policy or requires an approval that is missing."""

    exit_code = 7


class RuntimeUnavailableError(DevFlowError):
    """An execution runtime is not installed, not configured, or not authenticated."""

    exit_code = 8


class UnsupportedOptionError(DevFlowError):
    """A requested model, effort, or option is not supported by the selected runtime.

    DevFlow raises this instead of silently substituting a different configuration
    (spec CHAT-004).
    """

    exit_code = 9


class RuntimeExecutionError(DevFlowError):
    """An execution runtime started but failed."""

    exit_code = 10


class BusyError(DevFlowError):
    """A task could not start: its work tree or every run slot stayed busy (ORC-007)."""


class ChangedSinceError(PolicyError):
    """Undoing a task would overwrite what was changed after it."""


class GitError(DevFlowError):
    """A git command DevFlow needed failed (not installed, not a repository, no access)."""

    exit_code = 11
