"""Core domain records.

These pydantic models are the typed boundary between storage, services, runtimes,
and interfaces. They are serializable (spec 11.1) and carry no behavior beyond
validation.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from devflow.domain.enums import (
    ActionCategory,
    ApprovalState,
    CapabilityKind,
    CapabilityStatus,
    CleanupState,
    KnowledgeStatus,
    LearningState,
    MessageRole,
    Scope,
    SessionState,
    StepState,
    TaskState,
    ValidationStatus,
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class ToolStatus(Record):
    """A command-line tool a project uses, as found on the DevFlow host."""

    name: str
    path: str | None = None  # None: not on PATH
    version: str | None = None  # first line of `<tool> --version`
    pinned: str | None = None  # what the project's toolchain file asks for


class SuggestedCheck(Record):
    """A check command DevFlow could run; only the user sets it (ADR-024)."""

    name: str
    command: list[str]
    reason: str


class ProjectProfile(Record):
    """What DevFlow found in a project's files (spec 6.4: inspect conventions first).

    ``facts`` are one-line statements taken from the files (never guessed); they go
    into the context of runs in the project.
    """

    kinds: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)
    tools: list[ToolStatus] = Field(default_factory=list)
    suggested_checks: list[SuggestedCheck] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    inspected_at: str


class ProjectCheckDef(Record):
    """One of the project's own checks (for example its tests): argv, no shell."""

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")
    command: list[str] = Field(min_length=1, max_length=100)
    timeout_seconds: int = Field(default=600, ge=1, le=24 * 3600)


class Project(Record):
    id: str
    name: str
    root_path: str | None = None
    description: str = ""
    instructions: str = ""
    # DevFlow runs these itself after work in the project, in order (ADR-024).
    checks: list[ProjectCheckDef] = Field(default_factory=list)
    profile: ProjectProfile | None = None
    created_at: str
    updated_at: str


class Capability(Record):
    """A capability found for a project (spec 5.7).

    ``summary`` is what the user reviews before approving: transport, command and
    arguments or URL, and the names (never the values) of environment variables and
    headers. ``fingerprint`` covers the full definition; approval holds only while
    the definition still matches ``approved_fingerprint``.
    """

    id: str
    project_id: str
    kind: CapabilityKind
    name: str
    source: str
    transport: str
    summary: dict[str, Any] = Field(default_factory=dict)
    fingerprint: str
    status: CapabilityStatus
    status_reason: str | None = None
    approved_fingerprint: str | None = None
    present: bool = True
    decided_at: str | None = None
    created_at: str
    updated_at: str
    # What a task may do with the server unasked: nothing (ask), use the tools that only
    # read (read), or use every tool (all).
    tool_policy: Literal["ask", "read", "all"] = "ask"
    # What the server answered when DevFlow last connected to it, and when.
    probe: dict[str, Any] | None = None
    probed_at: str | None = None

    @property
    def enabled(self) -> bool:
        return (
            self.status == CapabilityStatus.APPROVED
            and self.present
            and self.approved_fingerprint == self.fingerprint
        )


class SubtaskBrief(Record):
    """A measurable part of a decomposed request (spec INT-005, INT-006)."""

    key: str
    title: str
    domain: str | None = None
    depends_on: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)


NeedKind = Literal["program", "mcp_server", "application", "modality"]
NeedStatus = Literal["available", "missing", "needs_approval", "unverified"]


class CapabilityNeed(Record):
    """Something the work needs beyond reading and editing files (SKL-002, SKL-003).

    ``kind``, ``name``, ``why`` and ``required`` are the interpreter's inference;
    ``status`` and ``detail`` are DevFlow's own check against this host, the project's
    MCP registry and the runtime, made when the brief is recorded and again before a run.
    """

    kind: NeedKind
    name: str
    why: str | None = None
    required: bool = True
    status: NeedStatus | None = None
    detail: str | None = None


class TaskBrief(Record):
    """Structured interpretation of a request (spec INT-001..INT-008).

    ``explicit_requirements`` hold what the user actually said; ``inferred_assumptions``
    hold anything DevFlow or a model filled in, so the two are never confused.
    ``clarifications`` are the user's answers to ``blocking_questions``.
    """

    summary: str = ""
    domain: str | None = None
    intended_output: str | None = None
    style: str | None = None
    complexity: Literal["low", "medium", "high"] | None = None
    constraints: list[str] = Field(default_factory=list)
    likely_tools: list[str] = Field(default_factory=list)
    explicit_requirements: list[str] = Field(default_factory=list)
    inferred_assumptions: list[str] = Field(default_factory=list)
    blocking_questions: list[str] = Field(default_factory=list)
    # Questions documentation or the web can answer: researched, not asked (INT-004).
    research_questions: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    subtasks: list[SubtaskBrief] = Field(default_factory=list)
    capability_needs: list[CapabilityNeed] = Field(default_factory=list)
    clarifications: list[str] = Field(default_factory=list)
    source: str | None = None  # runtime and model that produced it


class Task(Record):
    id: str
    project_id: str | None = None
    conversation_id: str | None = None
    parent_task_id: str | None = None
    title: str
    request_text: str
    state: TaskState
    brief: TaskBrief | None = None
    runtime: str | None = None
    requested_model: str | None = None
    requested_effort: str | None = None
    error: dict[str, Any] | None = None
    lease_owner: str | None = None
    lease_expires_at: str | None = None
    slot_workspace: str | None = None  # the work tree of a running task (ORC-007)
    slot_at: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None


class TaskStep(Record):
    id: str
    task_id: str
    step_key: str
    step_type: str
    state: StepState
    attempt: int = 1
    output: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    started_at: str | None = None
    finished_at: str | None = None


class ExecutionEvent(Record):
    """Append-only, redacted event (spec ORC-005). ``id`` is monotonically increasing."""

    id: int
    task_id: str | None = None
    session_id: str | None = None
    kind: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class Approval(Record):
    id: str
    task_id: str | None = None
    session_id: str | None = None
    category: ActionCategory
    target: str
    description: str
    consequences: str = ""
    # Machine-readable detail used when the approval is acted on, for example the
    # Claude Code permission rule to allow on resume.
    resolution_hint: dict[str, Any] = Field(default_factory=dict)
    state: ApprovalState = ApprovalState.PENDING
    requested_at: str
    decided_at: str | None = None
    decided_by: str | None = None
    channel: str | None = None
    decision_note: str | None = None


class ExecutionSession(Record):
    """A bounded runtime session. Never stores provider secrets (spec 10.2A)."""

    id: str
    task_id: str
    runtime: str
    model: str | None = None
    effort: str | None = None
    effective_model: str | None = None
    external_handle: str | None = None
    external_url: str | None = None
    state: SessionState = SessionState.CREATED
    learning_state: LearningState = LearningState.PENDING
    cleanup_state: CleanupState = CleanupState.PENDING
    cleanup_report: dict[str, Any] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    started_at: str
    ended_at: str | None = None


class ValidationRecord(Record):
    status: ValidationStatus
    checks_passed: list[str] = Field(default_factory=list)
    checks_failed: list[str] = Field(default_factory=list)
    unverified: list[str] = Field(default_factory=list)


class TaskOutcome(Record):
    """Concise structured result of a task (spec 10.2A TaskOutcome)."""

    task_id: str
    summary: str
    validation: ValidationRecord
    changed_files: list[str] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    open_issues: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class WorkflowVersionRecord(Record):
    id: str
    workflow_id: str
    version: int
    definition: dict[str, Any]
    status: KnowledgeStatus
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class Conversation(Record):
    id: str
    project_id: str | None = None
    title: str
    created_at: str
    updated_at: str
    permission_mode: str | None = None  # None: the setting
    limit_windows: int | None = None  # five-hour windows a request may use; None: the setting


class Message(Record):
    id: str
    conversation_id: str
    role: MessageRole
    content: str
    task_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class Attachment(Record):
    """A file the user attached to a chat message (CHAT-010)."""

    id: str
    conversation_id: str
    message_id: str | None = None
    task_id: str | None = None
    filename: str
    media_type: str
    size_bytes: int
    sha256: str
    stored_path: str  # relative to the attachments folder of the DevFlow home
    created_at: str
    removed_at: str | None = None  # the file was removed by the retention policy


class TaskImage(Record):
    """A picture one of the task's tools returned, such as a screen capture."""

    id: str
    task_id: str
    media_type: str
    size_bytes: int
    sha256: str
    stored_path: str  # relative to the images folder of the DevFlow home
    created_at: str
    removed_at: str | None = None


class ExperienceRecord(Record):
    """A lesson or fact with provenance (spec 4.3 selective learning, 10.4).

    Candidates are not used to influence later work until a person validates them.
    """

    id: str
    project_id: str | None = None
    scope: Scope
    status: KnowledgeStatus
    kind: str
    statement: str
    evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str
    invalidated_reason: str | None = None


class ResearchSource(Record):
    """A source a research call cited, with what DevFlow observed about it (RES-003).

    ``kind`` is the runtime's classification; ``fetched``/``http_status`` and
    ``in_search_results`` are DevFlow's own observations from the run's tool results.
    ``retrieved_at`` is set only for sources DevFlow saw fetched.
    """

    id: str
    bundle_id: str
    project_id: str | None = None
    position: int
    url: str
    title: str
    kind: Literal["official_docs", "third_party", "other"]
    excerpt: str
    fetched: bool
    http_status: int | None = None
    in_search_results: bool
    retrieved_at: str | None = None
    created_at: str


class ResearchFinding(Record):
    """A statement from research, kept apart from proof (RES-004).

    ``basis`` is the runtime's claim; ``backed_by_fetch`` is DevFlow's check that at
    least one cited source was fetched successfully in the same run. Neither proves the
    statement: DevFlow does not read the pages itself.
    """

    statement: str
    basis: Literal["documented", "third_party_claim", "hypothesis"]
    sources: list[int] = Field(default_factory=list)  # positions in the bundle's sources
    backed_by_fetch: bool = False


class ResearchBundle(Record):
    id: str
    task_id: str
    project_id: str | None = None
    session_id: str | None = None
    question: str
    summary: str
    findings: list[ResearchFinding] = Field(default_factory=list)
    sources: list[ResearchSource] = Field(default_factory=list)
    version_notes: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    runtime: str
    model: str | None = None
    created_at: str
