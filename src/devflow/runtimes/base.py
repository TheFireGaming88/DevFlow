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
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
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
    MESSAGE_READ = "runtime.message_read"  # a message sent during the run reached the model
    PERMISSION_DENIED = "runtime.permission_denied"
    RATE_LIMIT = "runtime.rate_limit"
    API_RETRY = "runtime.api_retry"
    WARNING = "runtime.warning"
    WAITING = "runtime.waiting"  # the runtime was started and is not ready yet
    ERROR = "runtime.error"
    DISPATCHED = "runtime.dispatched"
    RESULT = "runtime.result"


class RuntimeImage(_Model):
    """A picture a tool returned, such as a capture of Roblox Studio (base64)."""

    media_type: str
    data: str


class RuntimeEvent(_Model):
    kind: EventKind
    data: dict[str, Any] = Field(default_factory=dict)
    at: str = Field(default_factory=utcnow_iso)
    # Kept apart from ``data``: pictures go to files, not into the event log.
    images: list[RuntimeImage] = Field(default_factory=list, exclude=True)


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
    # Whether a run reads what the user writes while it works.
    live_messages: bool = False
    # Whether the runtime can hand parts of the work to helpers DevFlow describes.
    workers: bool = False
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
    # Instructions instead of the runtime's own: for DevFlow's small calls without tools.
    system_prompt: str | None = None
    # Tokens the context may grow beyond the runtime's setting before it is summarized.
    more_context: int = Field(default=0, ge=0)
    # None: the runtime's setting; 0: no limit.
    timeout_seconds: int | None = Field(default=None, ge=0)
    # How far the runtime may go without asking; None: the runtime's setting.
    permission_mode: str | None = None
    # Helpers the runtime may start, by name, as Claude Code's ``--agents`` entries.
    workers: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # The run stays open for messages from the cancel token's inbox.
    live: bool = False
    # Restrict the runtime's built-in tools to these (None: the runtime's default set).
    tools: list[str] | None = None
    # MCP servers the user approved in DevFlow, by name, as Claude Code's
    # ``mcpServers`` entries. Under the default policy nothing else is loaded.
    mcp_servers: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Of these, the ones the work cannot do without: a run that starts without one ends.
    required_servers: list[str] = Field(default_factory=list)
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


@dataclass
class LiveMessage:
    id: str  # DevFlow's message id
    text: str
    # What the runtime repeats when the message has reached the model.
    uuid: str = field(default_factory=lambda: str(uuid.uuid4()))
    sent: bool = False
    read: bool = False


class Inbox:
    """What the user writes to work that is already running (thread-safe).

    A message waits here until a runtime session takes it, so one written between two
    sessions of the same work reaches the next. What nobody read when the work ends goes
    back to the caller."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self._messages: list[LiveMessage] = []
        self._listening = False
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    def put(self, message_id: str, text: str) -> bool:
        """False when the work has ended and nobody will read it."""
        with self.lock:
            if self._closed:
                return False
            if any(m.id == message_id for m in self._messages):
                return True
            self._messages.append(LiveMessage(message_id, text))
            return True

    def listen(self) -> None:
        """A session starts reading; what an earlier one was sent but never read goes again."""
        with self.lock:
            self._listening = True
            for message in self._messages:
                message.sent = message.read

    def take(self) -> LiveMessage | None:
        with self.lock:
            if self._listening:
                for message in self._messages:
                    if not message.sent:
                        message.sent = True
                        return message
            return None

    def mark_read(self, message_uuid: str) -> str | None:
        """The id of the message the runtime repeated, if it is one of these."""
        with self.lock:
            for message in self._messages:
                if message.uuid == message_uuid and not message.read:
                    message.read = True
                    return message.id
            return None

    def stop_listening(self) -> bool:
        """The session gave its answer: stop, unless a message is still on its way."""
        with self.lock:
            if any(not m.read for m in self._messages):
                return False
            self._listening = False
            return True

    def close(self) -> list[str]:
        """The work is over: the ids of the messages nobody read."""
        with self.lock:
            self._closed = True
            self._listening = False
            return [m.id for m in self._messages if not m.read]


class AbandonedError(Exception):
    """The caller stopped waiting for this work; whatever it still does no longer counts."""


class CancelToken:
    """The caller's line to running work: stop it, or tell it something (thread-safe)."""

    def __init__(self) -> None:
        self.inbox = Inbox()
        self._event = threading.Event()
        self.reason: str | None = None
        self.paused_seconds = 0.0  # time spent waiting for the user, not counted as run time
        self.abandoned = False  # it did not react to the stop, and was ended without it
        self.closing = False  # DevFlow ends: work that only waits may go on another time

    def cancel(self, reason: str = "cancelled", *, closing: bool = False) -> None:
        self.reason = reason
        self.closing = closing
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        return self._event.wait(timeout)

    def check(self) -> None:
        """For work that may have been stuck: nothing may be recorded any more after this."""
        if self.abandoned:
            raise AbandonedError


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
