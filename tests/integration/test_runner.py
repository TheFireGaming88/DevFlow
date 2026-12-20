"""ExecutionRunner end to end with the fake Claude CLI and the routine adapter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings, RoutineProfile
from devflow.domain.enums import ApprovalState, SessionState, TaskState, ValidationStatus
from devflow.errors import InvalidTransitionError, RuntimeUnavailableError, ValidationError
from devflow.orchestrator.collector import delivery_instructions
from devflow.orchestrator.outcome_schema import OUTCOME_SCHEMA, check_outcome_shape
from devflow.orchestrator.runner import (
    ExecutionRunner,
    allow_rule_for,
    build_outcome,
    describe_denial,
)
from devflow.runtimes.base import (
    EventKind,
    PermissionDenial,
    RunRequest,
    RunResult,
    RuntimeAdapter,
    ValidatedRun,
)
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.claude_routine import ClaudeRoutineAdapter
from devflow.runtimes.registry import RuntimeRegistry
from tests.conftest import CLAUDE_FIXTURES, FakeClaude


def _outcome_fixture(tmp_path: Path, structured: dict[str, object]) -> Path:
    """The recorded success stream with a DevFlow-shaped structured outcome."""
    lines = (CLAUDE_FIXTURES / "structured_success.jsonl").read_text().splitlines()
    result = json.loads(lines[-1])
    result["structured_output"] = structured
    result["result"] = json.dumps(structured)
    path = tmp_path / "outcome.jsonl"
    path.write_text("\n".join([*lines[:-1], json.dumps(result)]) + "\n")
    return path


def _ctx(home: Path, adapters: list[RuntimeAdapter]) -> tuple[AppContext, ExecutionRunner]:
    ctx, _, _ = initialize(home)
    runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry(adapters))
    return ctx, runner


def _cli(fake: FakeClaude, env: dict[str, str]) -> ClaudeCliAdapter:
    return ClaudeCliAdapter(ClaudeCliSettings(executable=str(fake.path)), base_env=env)


GOOD = {
    "response": "Done. The answer is 42.",
    "summary": "Computed the answer.",
    "changed_files": ["src/app.py"],
    "decisions": ["kept the public API"],
    "open_issues": [],
    "checks": [
        {"name": "pytest", "status": "passed", "evidence": "12 passed"},
        {"name": "lint", "status": "not_run"},
    ],
    "lessons": [{"statement": "Run tests with -q", "evidence": "faster output"}],
}


def test_run_completes_with_outcome(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> None:
    env = fake_claude.env(str(_outcome_fixture(tmp_path, GOOD)))
    ctx, runner = _ctx(home, [_cli(fake_claude, env)])
    task = ctx.tasks.submit("compute the answer")
    summary = runner.run_task(task.id, runtime="claude-cli", model="haiku", effort="low")

    assert summary.task.state == TaskState.COMPLETED
    assert summary.session.state == SessionState.COMPLETED
    assert summary.session.external_handle == "00000000-0000-4000-8000-000000000001"
    assert summary.session.effective_model == "claude-haiku-5-5"
    assert summary.session.cleanup_report is not None
    outcome = ctx.tasks.outcome(task.id)
    assert outcome is not None
    assert outcome.summary == "Computed the answer."
    assert outcome.changed_files == ["src/app.py"]
    v = outcome.validation
    assert v.status == ValidationStatus.PARTIAL
    assert "structured outcome matches the DevFlow schema" in v.checks_passed
    assert any(c.startswith("model haiku ran as") for c in v.checks_passed)
    assert "runtime reported passed: pytest" in v.unverified
    assert any(u.startswith("effort low") for u in v.unverified)
    assert outcome.metrics["lessons"][0]["statement"] == "Run tests with -q"

    kinds = [e.kind for e in ctx.tasks.events(task.id)]
    assert kinds[0] == "task.received"
    for kind in (
        "task.plan",
        "session.started",
        "runtime.started",
        "runtime.result",
        "task.response",
        "task.outcome_recorded",
        "session.cleanup",
    ):
        assert kind in kinds
    response = next(e for e in ctx.tasks.events(task.id) if e.kind == "task.response")
    assert response.payload["text"] == "Done. The answer is 42."
    stored = ctx.tasks.get(task.id)
    assert stored.runtime == "claude-cli" and stored.requested_model == "haiku"
    assert stored.lease_owner is None
    argv = fake_claude.calls()[0]["argv"]
    assert isinstance(argv, list)
    assert json.loads(argv[argv.index("--json-schema") + 1]) == OUTCOME_SCHEMA
    assert task.id in argv[argv.index("--append-system-prompt") + 1]


def test_denial_then_approve_and_resume(home: Path, fake_claude: FakeClaude) -> None:
    ctx, runner = _ctx(home, [_cli(fake_claude, fake_claude.env("permission_denied.jsonl"))])
    task = ctx.tasks.submit("run python")
    summary = runner.run_task(task.id, runtime="claude-cli", model="haiku")
    assert summary.task.state == TaskState.AWAITING_APPROVAL
    assert len(summary.approvals) == 1
    approval = summary.approvals[0]
    assert approval.resolution_hint["allow_rule"] == 'Bash(python3 -c "print(41+1)")'
    assert approval.resolution_hint["external_session_id"] == "00000000-0000-4000-8000-000000000002"
    assert ctx.tasks.outcome(task.id) is None

    with pytest.raises(ValidationError, match="pending approvals"):
        runner.resume_task(task.id)
    ctx.approvals.decide(approval.id, approve=True, channel="cli")

    resumed_runner = ExecutionRunner(
        ctx.db,
        ctx.tasks,
        ctx.approvals,
        RuntimeRegistry([_cli(fake_claude, fake_claude.env("resume_approved.jsonl"))]),
    )
    resumed = resumed_runner.resume_task(task.id)
    assert resumed.task.state == TaskState.COMPLETED
    second = fake_claude.calls()[1]
    argv = second["argv"]
    assert isinstance(argv, list)
    assert argv[argv.index("--resume") + 1] == "00000000-0000-4000-8000-000000000002"
    assert argv[argv.index("--model") + 1] == "haiku"
    assert argv[argv.index("--allowedTools") :] == [
        "--allowedTools",
        'Bash(python3 -c "print(41+1)")',
    ]
    assert "Approved, now allowed" in str(second["stdin"])
    outcome = ctx.tasks.outcome(task.id)
    assert outcome is not None
    # The resumed fixture has no structured outcome: DevFlow records that as a failed check.
    assert outcome.validation.status == ValidationStatus.FAILED
    assert outcome.summary == "The command printed `42`."
    with ctx.db.read() as conn:
        rows = conn.execute(
            "SELECT COUNT(*) FROM execution_sessions WHERE task_id = ?", (task.id,)
        ).fetchone()
    assert rows[0] == 2


def test_denied_approval_is_reported_on_resume(home: Path, fake_claude: FakeClaude) -> None:
    ctx, runner = _ctx(home, [_cli(fake_claude, fake_claude.env("permission_denied.jsonl"))])
    task = ctx.tasks.submit("run python")
    summary = runner.run_task(task.id, runtime="claude-cli")
    ctx.approvals.decide(summary.approvals[0].id, approve=False, note="not now")
    runner.registry = RuntimeRegistry([_cli(fake_claude, fake_claude.env("resume_approved.jsonl"))])
    runner.resume_task(task.id)
    call = fake_claude.calls()[1]
    assert "--allowedTools" not in call["argv"]  # type: ignore[operator]
    assert "Not approved" in str(call["stdin"]) and "not now" in str(call["stdin"])


def test_failed_run_marks_task_failed(home: Path, fake_claude: FakeClaude) -> None:
    env = fake_claude.env("invalid_model.jsonl", exit_code=1)
    ctx, runner = _ctx(home, [_cli(fake_claude, env)])
    task = ctx.tasks.submit("anything")
    summary = runner.run_task(task.id, runtime="claude-cli", model="not-a-real-model-xyz")
    assert summary.task.state == TaskState.FAILED
    assert summary.session.state == SessionState.FAILED
    assert summary.task.error and summary.task.error["error_type"] == "api_error_404"


def test_unavailable_runtime_fails_task(home: Path, tmp_path: Path) -> None:
    adapter = ClaudeCliAdapter(ClaudeCliSettings(executable="nope-xyz"), base_env={"PATH": ""})
    ctx, runner = _ctx(home, [adapter])
    task = ctx.tasks.submit("anything")
    with pytest.raises(RuntimeUnavailableError):
        runner.run_task(task.id, runtime="claude-cli")
    assert ctx.tasks.get(task.id).state == TaskState.FAILED


def test_only_new_tasks_start(home: Path, fake_claude: FakeClaude) -> None:
    ctx, runner = _ctx(home, [_cli(fake_claude, fake_claude.env())])
    task = ctx.tasks.submit("anything")
    ctx.tasks.cancel(task.id)
    with pytest.raises(InvalidTransitionError):
        runner.run_task(task.id, runtime="claude-cli")
    with pytest.raises(InvalidTransitionError):
        runner.resume_task(task.id)


def test_cancelled_run_marks_task_cancelled(home: Path, fake_claude: FakeClaude) -> None:
    from devflow.runtimes.base import CancelToken

    ctx, runner = _ctx(home, [_cli(fake_claude, fake_claude.env(mode="hang"))])
    task = ctx.tasks.submit("long job")
    token = CancelToken()

    def on_event(event: object) -> None:
        if getattr(event, "kind", None) == EventKind.STARTED:
            token.cancel("stop")

    summary = runner.run_task(task.id, runtime="claude-cli", on_event=on_event, cancel=token)
    assert summary.task.state == TaskState.CANCELLED
    assert summary.session.state == SessionState.CANCELLED


class _FireOK:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> _FireOK:
        return self

    def __exit__(self, *a: object) -> None:
        pass

    def read(self) -> bytes:
        return self.body


def test_routine_dispatch_keeps_task_executing_and_survives_recovery(home: Path) -> None:
    body = json.dumps(
        {
            "type": "routine_fire",
            "claude_code_session_id": "session_01AB",
            "claude_code_session_url": "https://claude.ai/code/session_01AB",
        }
    ).encode()
    sent: list[bytes] = []

    def opener(request: object, timeout: float) -> _FireOK:
        sent.append(request.data)  # type: ignore[attr-defined]
        return _FireOK(body)

    adapter = ClaudeRoutineAdapter(
        RoutineProfile(name="cloud", routine_id="trig_1", token_ref="env:T"),
        secret_resolver=lambda ref: "sk-ant-oat01-" + "Z" * 30,
        opener=opener,
    )
    ctx, runner = _ctx(home, [adapter])
    task = ctx.tasks.submit("refactor the module in the cloud")
    summary = runner.run_task(task.id, runtime="routine:cloud")
    assert summary.result.status == "dispatched"
    assert summary.task.state == TaskState.EXECUTING
    assert summary.session.state == SessionState.RUNNING
    assert summary.session.external_url == "https://claude.ai/code/session_01AB"
    assert summary.session.metadata["external"] is True
    assert ctx.tasks.recover_interrupted() == []
    kinds = [e.kind for e in ctx.tasks.events(task.id)]
    assert "task.dispatched" in kinds and "session.cleanup" not in kinds
    text = json.loads(sent[0])["text"]
    assert text.startswith(f"DevFlow task: {task.id}\n\nrefactor the module in the cloud\n\n")
    assert text.endswith(delivery_instructions(task.id))


def test_pure_helpers() -> None:
    bash = PermissionDenial(tool_name="Bash", tool_input={"command": "  rm -rf build  "})
    assert allow_rule_for(bash) == "Bash(rm -rf build)"
    edit = PermissionDenial(tool_name="Edit", tool_input={"file_path": "/etc/hosts"})
    assert allow_rule_for(edit) == "Edit"
    assert "approving allows all Edit calls" in describe_denial(edit)
    assert describe_denial(bash) == "Bash: rm -rf build"
    assert check_outcome_shape(None) == ["missing"]
    assert check_outcome_shape({"response": "x", "summary": " "}) == [
        "'summary' must be a non-empty string"
    ]
    assert check_outcome_shape({"response": "x", "summary": "y", "checks": "no"}) == [
        "'checks' must be a list"
    ]


def test_build_outcome_statuses() -> None:
    run = ValidatedRun(
        request=RunRequest(prompt="x"),
        model=None,
        effort=None,
        model_status="runtime_default",
        effort_status="runtime_default",
    )
    passed = build_outcome("tsk_1", run, RunResult(status="succeeded", runtime="r", text="hi"))
    assert passed.validation.status == ValidationStatus.PASSED
    assert passed.summary == "hi"
    failing = build_outcome(
        "tsk_1",
        run,
        RunResult(
            status="succeeded",
            runtime="r",
            structured_output={
                "response": "a",
                "summary": "b",
                "checks": [{"name": "tests", "status": "failed"}],
            },
        ),
    )
    assert failing.validation.status == ValidationStatus.FAILED
    assert failing.validation.checks_failed == ["runtime reported failed: tests"]


def test_approval_states_after_terminal(home: Path, fake_claude: FakeClaude) -> None:
    ctx, runner = _ctx(home, [_cli(fake_claude, fake_claude.env("permission_denied.jsonl"))])
    task = ctx.tasks.submit("run python")
    summary = runner.run_task(task.id, runtime="claude-cli")
    ctx.tasks.cancel(task.id)
    assert ctx.approvals.get(summary.approvals[0].id).state == ApprovalState.EXPIRED


def test_run_with_recorded_devflow_outcome_stream(home: Path, fake_claude: FakeClaude) -> None:
    env = fake_claude.env("outcome_schema_success.jsonl")
    ctx, runner = _ctx(home, [_cli(fake_claude, env)])
    task = ctx.tasks.submit("Reply with the single word ok.")
    summary = runner.run_task(task.id, runtime="claude-cli", model="haiku", effort="low")
    assert summary.task.state == TaskState.COMPLETED
    outcome = ctx.tasks.outcome(task.id)
    assert outcome is not None
    assert outcome.validation.status == ValidationStatus.PARTIAL  # effort is unverifiable
    assert outcome.validation.checks_failed == []
    response = next(e for e in ctx.tasks.events(task.id) if e.kind == "task.response")
    assert response.payload["text"] == "ok"
