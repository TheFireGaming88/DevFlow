"""Provider-neutral runtime adapter interface (spec 5.2, 8.6, CONV-003).

An adapter turns a :class:`RunRequest` into a stream of normalized
:class:`RuntimeEvent` objects and a final :class:`RunResult`. Adapters never decide
task state; the orchestrator does that from the result.

``execute`` is synchronous and reports events through a callback. Interfaces that
need concurrency (the web server, future mobile clients) run it in a worker thread
and read events back from the append-only event log.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from devflow.core.clock import utcnow_iso


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EventKind(StrEnum):
    PROCESS = "runtime.process"  # a local runtime process was spawned (pid, command)
    STARTED = "runtime.started"
    TEXT = "runtime.text"
    TOOL_USE = "runtime.tool_use"
    TOOL_RESULT = "runtime.tool_result"
    PERMISSION_DENIED = "runtime.permission_denied"
    RATE_LIMIT = "runtime.rate_limit"
    API_RETRY = "runtime.api_retry"
    WARNING = "runtime.warning"
    ERROR = "runtime.error"
    DISPATCHED = "runtime.dispatched"
    RESULT = "runtime.result"


class RuntimeEvent(_Model):
    kind: EventKind
    data: dict[str, Any] = Field(default_factory=dict)
    at: str = Field(default_factory=utcnow_iso)


EventSink = Callable[[RuntimeEvent], None]


class Capabilities(_Model):
    """What an adapter can actually do. Shown to the user; never optimistic."""

    streaming: bool
    model_selection: Literal["per_run", "fixed_by_profile", "none"]
    effort_selection: Literal["per_run", "fixed_by_profile", "none"]
    structured_output: bool
    approvals: Literal["deny_and_resume", "none"]
    # Whether a run can also wait for the user's answer and go on in the same turn.
    inline_approvals: bool = False
    resume: bool
    cancel: bool
    result_retrieval: Literal["inline", "external"]
    billing: str
    # "devflow": DevFlow decides which MCP servers run (approved ones only);
    # "runtime": the runtime's own configuration decides (DevFlow passes nothing).
    mcp: Literal["devflow", "runtime"] = "runtime"
    # Whether the runtime can read files on the DevFlow host outside the project
    # folder, such as chat attachments (CHAT-010).
    local_files: bool = False
    # Whether the runtime loads agent skills from a folder DevFlow gives it.
    skills: bool = False
    # Whether the runtime's tools run on the DevFlow host, so a program DevFlow finds
    # on PATH here is one the runtime can run too.
    runs_on_host: bool = False
    # What the runtime's models take in and produce beyond text (MOD-002), such as
    # "image_input". A modality that is not listed is unknown, not absent.
    modalities: dict[str, bool] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class RuntimeStatus(_Model):
    name: str
    kind: str
    available: bool
    detail: str
    # Why it is not available, when the user can do something about it.
    problem: Literal["missing", "outdated", "signed_out", "no_answer"] | None = None
    version: str | None = None
    auth: dict[str, Any] = Field(default_factory=dict)
    capabilities: Capabilities
    warnings: list[str] = Field(default_factory=list)


class RunRequest(_Model):
    prompt: str = Field(min_length=1)
    cwd: Path | None = None
    model: str | None = None
    effort: str | None = None
    output_schema: dict[str, Any] | None = None
    resume_session_id: str | None = None
    extra_allowed_tools: list[str] = Field(default_factory=list)
    append_system_prompt: str | None = None
    timeout_seconds: int | None = Field(default=None, ge=1)
    # Restrict the runtime's built-in tools to these (None: the runtime's default set).
    tools: list[str] | None = None
    # MCP servers the user approved in DevFlow, by name, as Claude Code's
    # ``mcpServers`` entries. Under the default policy nothing else is loaded.
    mcp_servers: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Permission rules from each server's tool policy.
    mcp_allowed_tools: list[str] = Field(default_factory=list)
    mcp_denied_tools: list[str] = Field(default_factory=list)
    # The MCP server that asks the user about calls needing permission while the run
    # waits. None: such calls are denied and become approvals after the run.
    approval_server: dict[str, Any] | None = None
    # Folders outside ``cwd`` the runtime may read: the task's attachments (CHAT-010).
    add_dirs: list[Path] = Field(default_factory=list)


class ValidatedRun(_Model):
    """A request the adapter accepted, plus what it decided while validating."""

    request: RunRequest
    model: str | None
    effort: str | None
    # How sure DevFlow is that the requested model/effort will actually apply.
    model_status: Literal["verified_after_run", "fixed_by_profile", "runtime_default"]
    effort_status: Literal["requested", "unknown_support", "fixed_by_profile", "runtime_default"]
    # Models the runtime may switch to when ``model`` is busy or unavailable (MOD-007).
    fallback_models: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PermissionDenial(_Model):
    tool_name: str
    tool_use_id: str | None = None
    tool_input: dict[str, Any] = Field(default_factory=dict)
    reason: str | None = None


RunStatus = Literal["succeeded", "failed", "cancelled", "timed_out", "dispatched"]


class RunResult(_Model):
    status: RunStatus
    runtime: str
    external_session_id: str | None = None
    external_url: str | None = None
    requested_model: str | None = None
    requested_effort: str | None = None
    effective_models: list[str] = Field(default_factory=list)
    text: str | None = None
    structured_output: dict[str, Any] | None = None
    permission_denials: list[PermissionDenial] = Field(default_factory=list)
    error: str | None = None
    error_type: str | None = None
    exit_code: int | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status in ("succeeded", "dispatched")


class CleanupReport(_Model):
    """What cleanup actually did, stated exactly (spec CONV-007)."""

    removed: list[str] = Field(default_factory=list)
    retained: list[str] = Field(default_factory=list)
    user_action_required: list[str] = Field(default_factory=list)


class CancelToken:
    """Thread-safe cancellation flag shared between the caller and an adapter."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self.reason: str | None = None
        self.paused_seconds = 0.0  # time spent waiting for the user, not counted as run time

    def cancel(self, reason: str = "cancelled") -> None:
        self.reason = reason
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        return self._event.wait(timeout)


class RuntimeAdapter(Protocol):
    name: str
    kind: str

    def capabilities(self) -> Capabilities: ...

    def describe(self, *, refresh: bool = False) -> RuntimeStatus: ...

    def validate(self, request: RunRequest) -> ValidatedRun: ...

    def execute(
        self, run: ValidatedRun, on_event: EventSink, cancel: CancelToken | None = None
    ) -> RunResult: ...

    def cleanup(self, result: RunResult) -> CleanupReport: ...
