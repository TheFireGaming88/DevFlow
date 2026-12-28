"""Enumerations used across the domain model."""

from __future__ import annotations

from enum import StrEnum


class TaskState(StrEnum):
    """Explicit task states (spec ORC-002)."""

    RECEIVED = "received"
    INTERPRETING = "interpreting"
    RESEARCHING = "researching"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"
    EXECUTING = "executing"
    VALIDATING = "validating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class SessionState(StrEnum):
    """Lifecycle of one bounded execution session (spec CONV-002)."""

    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CleanupState(StrEnum):
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"


class LearningState(StrEnum):
    PENDING = "pending"
    DONE = "done"
    SKIPPED = "skipped"
    FAILED = "failed"


class ApprovalState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


class ActionCategory(StrEnum):
    """Sensitive action categories that require explicit approval (spec 9.1)."""

    INSTALL_CAPABILITY = "install_capability"
    GRANT_PERMISSION = "grant_permission"
    EXECUTE_UNTRUSTED_CODE = "execute_untrusted_code"
    DESTRUCTIVE_FILE_OPERATION = "destructive_file_operation"
    MODIFY_GLOBAL_SETTINGS = "modify_global_settings"
    PUBLISH_EXTERNAL = "publish_external"
    SPEND_MONEY = "spend_money"
    UPLOAD_PRIVATE_DATA = "upload_private_data"
    MODIFY_OUTSIDE_WORKSPACE = "modify_outside_workspace"
    # A tool call that an execution runtime denied because nobody could approve it
    # at that moment (for example Claude Code with --permission-prompts none).
    RUNTIME_TOOL_PERMISSION = "runtime_tool_permission"
    # A human_approval step of a workflow: the run waits for the user's go-ahead.
    WORKFLOW_GATE = "workflow_gate"
    # Nothing risky: a question about how the work should run, such as the model.
    CHOICE = "choice"


class Scope(StrEnum):
    """Knowledge scope (spec 10.3, 10.4)."""

    GLOBAL = "global"
    DOMAIN = "domain"
    PROJECT = "project"
    TASK = "task"


class KnowledgeStatus(StrEnum):
    CANDIDATE = "candidate"
    VALIDATED = "validated"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class ValidationStatus(StrEnum):
    PASSED = "passed"
    PARTIAL = "partial"
    FAILED = "failed"
    UNVERIFIED = "unverified"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class CapabilityKind(StrEnum):
    """What a capability is (spec SKL-010)."""

    MCP_SERVER = "mcp_server"  # executable or remote tool server
    # Instructions Claude Code loads from the project's .claude/skills or .claude/commands;
    # some carry scripts. Listed for review; Claude Code, not DevFlow, decides loading.
    SKILL = "skill"


class CapabilityStatus(StrEnum):
    DISCOVERED = "discovered"  # found, not approved: never enabled
    APPROVED = "approved"  # enabled for runs while its definition is unchanged
    DISABLED = "disabled"  # approved before, switched off by the user
    REJECTED = "rejected"
