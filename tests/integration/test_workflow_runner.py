"""Workflow execution: runtime steps, DevFlow-run checks, refinement, approval gates."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import ActionCategory, StepState, TaskState, ValidationStatus
from devflow.domain.workflow import load_workflow_file, parse_workflow
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.orchestrator.runner import (
    INTERRUPTED_RESTART_NOTE,
    INTERRUPTED_RESUME_PROMPT,
    ExecutionRunner,
)
from devflow.orchestrator.workflow_runner import (
    STEP_PREFIX,
    WorkflowExecutor,
    execution_issues,
    execution_order,
)
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import tasks as tasks_repo
from devflow.storage.repositories import workflows as workflows_repo
from tests.conftest import CLAUDE_FIXTURES, REPO_ROOT, FakeClaude
from tests.integration.test_chat_service import GOOD

SESSION = "00000000-0000-4000-8000-000000000001"
HAS_OK = [
    sys.executable,
    "-c",
    "import pathlib,sys; sys.exit(0 if pathlib.Path('ok.txt').exists() else 1)",
]


def structured(tmp_path: Path, base: str, name: str, data: dict[str, Any] = GOOD) -> str:
    lines = (CLAUDE_FIXTURES / base).read_text().splitlines()
    result = json.loads(lines[-1])
    result["structured_output"] = data
    path = tmp_path / name
    path.write_text("\n".join([*lines[:-1], json.dumps(result)]) + "\n")
    return str(path)


class Env:
    def __init__(self, home: Path, fake: FakeClaude, tmp_path: Path, **kw: str) -> None:
        self.ctx: AppContext = initialize(home)[0]
        self.fake = fake
        self.workdir = tmp_path / "work"
        self.workdir.mkdir(exist_ok=True)
        self.good = structured(tmp_path, "structured_success.jsonl", "good.jsonl")
        self.use(**kw)

    def use(self, **kw: str) -> None:
        env = self.fake.env(kw.pop("fixture", self.good), **kw)
        adapter = ClaudeCliAdapter(
            ClaudeCliSettings(executable=str(self.fake.path)),
            base_env=env,  # type: ignore[arg-type]
        )
        self.runner = ExecutionRunner(
            self.ctx.db, self.ctx.tasks, self.ctx.approvals, RuntimeRegistry([adapter])
        )
        self.workflows = WorkflowExecutor(
            self.ctx.db,
            self.ctx.tasks,
            self.runner,
            self.ctx.approvals,
            ContextBuilder(self.ctx.db, self.ctx.settings.context),
        )

    def register(self, data: dict[str, Any]) -> None:
        wf = parse_workflow(data)
        with self.ctx.db.transaction() as conn:
            workflows_repo.register_version(conn, wf, provenance={"source": "test"})

    def start(self, wf_id: str = "test.flow", **kw: Any) -> Any:
        return self.workflows.start(
            wf_id, "make ok.txt", runtime="claude-cli", cwd=self.workdir, **kw
        )

    def steps(self, task_id: str) -> dict[str, Any]:
        with self.ctx.db.read() as conn:
            return {
                s.step_key[len(STEP_PREFIX) :]: s
                for s in tasks_repo.get_steps(conn, task_id)
                if s.step_key.startswith(STEP_PREFIX)
            }


def flow(*steps: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"id": "test.flow", "version": 1, "domain": "general", "steps": list(steps), **extra}


RUN = {"id": "build", "type": "runtime_execution", "prompt": "Create ok.txt."}
CHECK = {
    "id": "has_ok",
    "type": "deterministic_validation",
    "depends_on": ["build"],
    "command": HAS_OK,
}
FIX = {
    "id": "fix",
    "type": "conditional_refinement",
    "depends_on": ["has_ok"],
    "condition": {"step": "has_ok", "status": ["failed"]},
}


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    return Env(home, fake_claude, tmp_path)


def test_runtime_step_then_devflow_check_passes(env: Env) -> None:
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "ok"}}))
    env.register(
        flow({"id": "context", "type": "context"}, {**RUN, "depends_on": ["context"]}, CHECK)
    )
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    assert [s.status for s in summary.steps] == ["completed"] * 3
    outcome = summary.outcome
    assert outcome is not None and outcome.validation.status != ValidationStatus.FAILED
    assert any(
        line.startswith("DevFlow check has_ok:") and "passed" in line
        for line in outcome.validation.checks_passed
    )
    assert outcome.metrics["workflow"] == "test.flow v1"
    (call,) = env.fake.calls()
    stdin = str(call["stdin"])
    assert "# Workflow test.flow v1, step build" in stdin and "Create ok.txt." in stdin
    assert "DevFlow runs these checks itself afterwards" in stdin
    assert "do not run them yourself" in stdin
    assert call["cwd"] == str(env.workdir)
    steps = env.steps(summary.task.id)
    assert steps["has_ok"].output["exit_code"] == 0
    assert steps["context"].output["chars"] >= 0


def test_failed_required_check_fails_the_task_with_the_output(env: Env) -> None:
    env.register(flow(RUN, CHECK))
    summary = env.start()

    assert summary.task.state == TaskState.FAILED
    outcome = summary.outcome
    assert outcome is not None and outcome.validation.status == ValidationStatus.FAILED
    assert any("has_ok" in line and "exit 1" in line for line in outcome.validation.checks_failed)
    assert env.steps(summary.task.id)["has_ok"].state == StepState.FAILED


def test_optional_check_failure_is_reported_not_fatal(env: Env) -> None:
    env.register(flow(RUN, {**CHECK, "required": False, "on_failure": "continue"}))
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    assert summary.outcome is not None
    assert summary.outcome.validation.status == ValidationStatus.PARTIAL
    assert any("(optional check)" in u for u in summary.outcome.validation.unverified)


def test_refinement_continues_the_session_with_the_failure_and_rechecks(env: Env) -> None:
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"2": {"ok.txt": "ok"}}))
    env.register(flow(RUN, CHECK, {**FIX, "prompt": "Make the check pass."}))
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    _, second = env.fake.calls()
    argv = second["argv"]
    assert isinstance(argv, list) and argv[argv.index("--resume") + 1] == SESSION
    stdin = str(second["stdin"])
    assert "exit code: 1" in stdin and "pathlib" in stdin and "Make the check pass." in stdin
    steps = env.steps(summary.task.id)
    assert steps["has_ok"].state == StepState.COMPLETED and steps["has_ok"].attempt == 2
    assert steps["fix"].output["cycles"] == 1
    assert summary.outcome is not None
    assert any("has_ok" in p and "passed" in p for p in summary.outcome.validation.checks_passed)


def _counting_check(tmp_path: Path) -> dict[str, Any]:
    """A check that always fails, saying how many times it ran (so its output changes)."""
    script = (
        "import pathlib,sys; p=pathlib.Path(sys.argv[1]); "
        "n=int(p.read_text()) + 1 if p.exists() else 1; p.write_text(str(n)); "
        "print('still broken, attempt', n); sys.exit(1)"
    )
    return {**CHECK, "command": [sys.executable, "-c", script, str(tmp_path / "count.txt")]}


def test_refinement_stops_at_the_cycle_budget(env: Env, tmp_path: Path) -> None:
    check = _counting_check(tmp_path)
    env.register(flow(RUN, check, FIX, budgets={"max_refinement_cycles": 2}))
    summary = env.start()

    assert summary.task.state == TaskState.FAILED
    assert len(env.fake.calls()) == 3
    fix = env.steps(summary.task.id)["fix"]
    assert fix.state == StepState.FAILED and fix.output["still_failing"] == ["has_ok"]
    assert any("max_refinement_cycles (2)" in s.detail for s in summary.steps)


def test_refinement_stops_early_when_the_failure_does_not_change(env: Env) -> None:
    # The fix writes nothing, so the check fails the same way again (timings aside).
    slow = {
        **CHECK,
        "command": [
            sys.executable,
            "-c",
            "import sys,time; t=time.time(); print(f'1 failed in {t % 1:.3f}s'); sys.exit(1)",
        ],
    }
    env.register(flow(RUN, slow, FIX, budgets={"max_refinement_cycles": 3}))
    summary = env.start()

    assert summary.task.state == TaskState.FAILED
    assert len(env.fake.calls()) == 2  # the work and one fix, not three fixes
    fix = env.steps(summary.task.id)["fix"]
    assert fix.output["cycles"] == 1 and fix.output["still_failing"] == ["has_ok"]
    assert any("same output; stopped early" in s.detail for s in summary.steps)


def test_runtime_call_budget_is_enforced(env: Env) -> None:
    env.register(flow(RUN, CHECK, FIX, budgets={"max_runtime_calls": 1}))
    summary = env.start()

    assert summary.task.state == TaskState.FAILED
    assert len(env.fake.calls()) == 1
    assert env.steps(summary.task.id)["fix"].output["cycles"] == 0


def test_approval_gate_pauses_then_resume_runs_the_rest(env: Env) -> None:
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "ok"}}))
    gate = {"id": "go", "type": "human_approval", "prompt": "Start the build?"}
    env.register(flow(gate, {**RUN, "depends_on": ["go"]}, CHECK))
    paused = env.start()

    assert paused.paused and paused.task.state == TaskState.AWAITING_APPROVAL
    (approval,) = paused.approvals
    assert approval.category == ActionCategory.WORKFLOW_GATE
    assert approval.description == "Start the build?"
    assert env.fake.calls() == []
    with pytest.raises(InvalidTransitionError, match="pending approvals"):
        env.workflows.resume(paused.task.id)
    with pytest.raises(InvalidTransitionError, match="workflow resume"):
        env.runner.resume_task(paused.task.id)

    env.ctx.approvals.decide(approval.id, approve=True)
    done = env.workflows.resume(paused.task.id)
    assert done.task.state == TaskState.COMPLETED
    assert len(env.fake.calls()) == 1
    assert [s.status for s in done.steps] == ["completed", "completed", "completed"]


def test_denied_gate_fails_without_running_anything(env: Env) -> None:
    gate = {"id": "go", "type": "human_approval"}
    env.register(flow(gate, {**RUN, "depends_on": ["go"]}, CHECK))
    paused = env.start()
    env.ctx.approvals.decide(paused.approvals[0].id, approve=False, note="not today")

    done = env.workflows.resume(paused.task.id)
    assert done.task.state == TaskState.FAILED
    assert env.fake.calls() == []
    assert any(s.detail == "not approved: not today" for s in done.steps)


def test_blocked_tool_call_pauses_and_resumes_the_same_session(env: Env, tmp_path: Path) -> None:
    denied = structured(tmp_path, "permission_denied.jsonl", "denied.jsonl")
    approved = structured(tmp_path, "resume_approved.jsonl", "approved.jsonl")
    env.use(
        fixture="",
        FAKE_CLAUDE_SEQUENCE=f"{denied},{approved}",
        FAKE_CLAUDE_WRITES=json.dumps({"2": {"ok.txt": "ok"}}),
    )
    env.register(flow(RUN, CHECK))
    paused = env.start()

    assert paused.paused
    (approval,) = paused.approvals
    assert approval.category == ActionCategory.RUNTIME_TOOL_PERMISSION
    env.ctx.approvals.decide(approval.id, approve=True)
    done = env.workflows.resume(paused.task.id)

    assert done.task.state == TaskState.COMPLETED
    argv = env.fake.calls()[1]["argv"]
    assert isinstance(argv, list)
    assert argv[argv.index("--resume") + 1] == "00000000-0000-4000-8000-000000000002"
    assert 'Bash(python3 -c "print(41+1)")' in argv
    assert "Approved, now allowed" in str(env.fake.calls()[1]["stdin"])


def test_unsupported_steps_are_refused_before_anything_runs(env: Env) -> None:
    example = load_workflow_file(REPO_ROOT / "examples/workflows/roblox.organic_character.yaml")
    issues = execution_issues(example, inputs={})
    joined = "\n".join(issues)
    assert "type capability_discovery cannot run yet" in joined
    assert "type research cannot run yet" not in joined
    assert "integration 'maya' is not available" in joined
    assert "technical_validation: deterministic_validation needs a command" in joined
    assert "missing inputs: character_description, style" in joined

    env.register(example.model_dump(mode="json"))
    with pytest.raises(ValidationError, match="cannot run"):
        env.workflows.start("roblox.organic_character", "a dog", runtime="claude-cli")
    assert env.ctx.tasks.list_tasks() == []
    assert env.fake.calls() == []


def test_inputs_are_checked_and_passed_to_the_first_call(env: Env) -> None:
    env.register(flow(RUN, inputs=[{"name": "style"}]))
    with pytest.raises(ValidationError, match="missing inputs: style"):
        env.start()
    with pytest.raises(ValidationError, match="unknown inputs: colour"):
        env.start(inputs={"style": "cartoon", "colour": "red"})
    summary = env.start(inputs={"style": "cartoon"})
    assert summary.task.state == TaskState.COMPLETED
    assert "- style: cartoon" in str(env.fake.calls()[0]["stdin"])


def test_gates_run_before_checks_in_parallel_branches() -> None:
    wf = parse_workflow(
        flow(
            RUN,
            CHECK,
            {"id": "ship", "type": "human_approval", "depends_on": ["build"]},
        )
    )
    assert execution_order(wf) == ["build", "ship", "has_ok"]
    gated_after_check = parse_workflow(
        flow(RUN, CHECK, {"id": "ship", "type": "human_approval", "depends_on": ["has_ok"]})
    )
    assert "approval gates must come before the checks" in "; ".join(
        execution_issues(gated_after_check, inputs={})
    )


def test_interrupted_check_resumes_without_another_runtime_call(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "ok"}}))
    env.register(flow(RUN, CHECK))
    from devflow.orchestrator import workflow_runner

    def stop(self: Any, step: Any) -> dict[str, Any]:
        raise KeyboardInterrupt

    monkeypatch.setattr(workflow_runner._Run, "_check", stop)
    with pytest.raises(KeyboardInterrupt):
        env.start()
    (task,) = env.ctx.tasks.list_tasks()
    assert task.state == TaskState.VALIDATING
    with pytest.raises(InvalidTransitionError, match="paused or interrupted"):
        env.workflows.resume(task.id)

    monkeypatch.undo()
    assert [t.id for t in env.ctx.tasks.recover_interrupted()] == [task.id]
    done = env.workflows.resume(task.id)
    assert done.task.state == TaskState.COMPLETED
    assert len(env.fake.calls()) == 1
    assert done.steps[0].status == "done earlier"


def test_interrupted_runtime_step_is_told_to_check_the_workspace(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.register(flow(RUN, {**RUN, "id": "polish", "depends_on": ["build"]}))
    original = ExecutionRunner.run_session
    calls = {"n": 0}

    def flaky(self: Any, *args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 2:
            raise KeyboardInterrupt
        return original(self, *args, **kwargs)

    monkeypatch.setattr(ExecutionRunner, "run_session", flaky)
    with pytest.raises(KeyboardInterrupt):
        env.start()
    (task,) = env.ctx.tasks.list_tasks()
    env.ctx.tasks.recover_interrupted()
    done = env.workflows.resume(task.id)

    assert done.task.state == TaskState.COMPLETED
    _, second = env.fake.calls()
    assert INTERRUPTED_RESUME_PROMPT in str(second["stdin"])
    assert INTERRUPTED_RESTART_NOTE not in str(second["stdin"])
    argv = second["argv"]
    assert isinstance(argv, list) and argv[argv.index("--resume") + 1] == SESSION


def test_the_runnable_example_has_no_execution_issues() -> None:
    wf = load_workflow_file(REPO_ROOT / "examples/workflows/general.change_with_tests.yaml")
    assert execution_issues(wf, inputs={}) == []
    assert execution_order(wf) == ["context", "implement", "tests", "fix", "learn"]


def test_skipped_refinement_does_not_block_later_steps(env: Env) -> None:
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "ok"}}))
    env.register(flow(RUN, CHECK, FIX, {"id": "learn", "type": "learning", "depends_on": ["fix"]}))
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    assert [(s.id, s.status) for s in summary.steps] == [
        ("build", "completed"),
        ("has_ok", "completed"),
        ("fix", "skipped"),
        ("learn", "completed"),
    ]


def test_check_writes_into_a_folder_made_for_that_run(env: Env, tmp_path: Path) -> None:
    seen = tmp_path / "seen.txt"  # outside the project: where the check says it wrote
    script = (
        "import pathlib,sys; out=pathlib.Path(sys.argv[1]); out.write_text('built');"
        "pathlib.Path(sys.argv[2]).write_text(str(out)); print('Built project to', out)"
    )
    build = {
        "id": "build_check",
        "type": "deterministic_validation",
        "depends_on": ["build"],
        "command": [sys.executable, "-c", script, "{tmp}/place.rbxl", str(seen)],
    }
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "ok"}}))
    env.register(flow(RUN, build))
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    written = Path(seen.read_text())
    assert written.name == "place.rbxl" and env.workdir not in written.parents
    assert not written.parent.exists()  # removed after the check
    output = env.steps(summary.task.id)["build_check"].output
    assert f"Built project to {{tmp}}{os.sep}place.rbxl" in output["output"]  # stable, no temp path
    assert output["command"][3] == "{tmp}/place.rbxl"


MISSING = "devflow-test-no-such-program"


def test_a_check_whose_program_is_missing_is_unverified_not_fixed(env: Env) -> None:
    missing = {
        **CHECK,
        "id": "lint",
        "command": [MISSING, "--check"],
        "retry": {"max_attempts": 3, "backoff_seconds": 0},
    }
    fix = {**FIX, "depends_on": ["has_ok", "lint"], "condition": {"steps": ["has_ok", "lint"]}}
    fix["condition"]["status"] = ["failed"]
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "ok"}}))
    env.register(flow(RUN, CHECK, missing, fix))
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    statuses = {s.id: s.status for s in summary.steps}
    assert statuses == {
        "build": "completed",
        "has_ok": "completed",
        "lint": "skipped",
        "fix": "skipped",
    }
    assert len(env.fake.calls()) == 1  # no fix round for a program that is not there
    lint = env.steps(summary.task.id)["lint"]
    assert lint.state == StepState.SKIPPED and lint.output["attempt"] == 1  # not retried
    outcome = summary.outcome
    assert outcome is not None and outcome.validation.status == ValidationStatus.PARTIAL
    assert (
        f"DevFlow check lint: `{MISSING} --check` not run: program not found ({MISSING}); "
        "not verified" in outcome.validation.unverified
    )
    stdin = str(env.fake.calls()[0]["stdin"])
    cannot, runs = stdin.split("DevFlow runs these checks itself")
    assert "cannot run on this machine (program not found)" in cannot
    assert f"- `{MISSING} --check`" in cannot and f"`{MISSING}" not in runs


def test_a_relative_program_is_looked_up_in_the_project_folder(env: Env, tmp_path: Path) -> None:
    from devflow.orchestrator.workflow_runner import program_found

    script = env.workdir / "tools" / "lint.sh"
    assert not program_found(["./tools/lint.sh"], env.workdir)
    script.parent.mkdir()
    script.write_text("#!/bin/sh\nexit 0\n")
    if sys.platform != "win32":  # Windows has no executable bit
        assert not program_found(["./tools/lint.sh"], env.workdir)
    script.chmod(0o755)
    assert program_found(["./tools/lint.sh"], env.workdir)
    assert not program_found(["./tools/lint.sh"], tmp_path)  # another folder
    assert program_found([sys.executable, "-c", "pass"], None)
    assert not program_found([], env.workdir)


SAME_FAILURE = {
    **CHECK,
    "command": [sys.executable, "-c", "import sys; print('error: still broken'); sys.exit(1)"],
}
ESCALATING_FIX = {**FIX, "escalate": {"model": "sonnet", "effort": "high"}}


def _flag(call: dict[str, Any], flag: str) -> str | None:
    argv = [str(a) for a in call["argv"]]  # type: ignore[attr-defined]
    return argv[argv.index(flag) + 1] if flag in argv else None


def test_an_unchanged_failure_escalates_once_then_stops(env: Env) -> None:
    env.register(flow(RUN, SAME_FAILURE, ESCALATING_FIX, budgets={"max_refinement_cycles": 3}))
    summary = env.start(model="haiku", effort="low")

    assert summary.task.state == TaskState.FAILED
    work, fix, escalated = env.fake.calls()
    assert (_flag(work, "--model"), _flag(fix, "--model")) == ("haiku", "haiku")
    assert (_flag(escalated, "--model"), _flag(escalated, "--effort")) == ("sonnet", "high")
    assert _flag(escalated, "--resume") == _flag(fix, "--resume")  # the same session
    out = env.steps(summary.task.id)["fix"].output
    assert out["cycles"] == 2 and out["escalated"] is True
    detail = next(s.detail for s in summary.steps if s.id == "fix")
    assert "stopped early (also with model sonnet and effort high)" in detail
    (event,) = [e for e in env.ctx.tasks.events(summary.task.id) if e.kind == "workflow.escalated"]
    assert event.payload == {"step": "fix", "after_cycle": 1, "model": "sonnet", "effort": "high"}


def test_the_escalated_round_can_fix_it(env: Env, tmp_path: Path) -> None:
    # The escalated call reports the stronger model, as the real CLI does on a resume.
    sonnet = tmp_path / "sonnet.jsonl"
    sonnet.write_text(Path(env.good).read_text().replace("claude-haiku-5-5", "claude-sonnet-5-5"))
    env.use(
        FAKE_CLAUDE_WRITES=json.dumps({"3": {"ok.txt": "ok"}}),
        FAKE_CLAUDE_SEQUENCE=f"{env.good},{env.good},{sonnet}",
    )
    env.register(flow(RUN, CHECK, ESCALATING_FIX, budgets={"max_refinement_cycles": 3}))
    summary = env.start(model="haiku")

    assert summary.task.state == TaskState.COMPLETED
    assert len(env.fake.calls()) == 3
    assert summary.outcome is not None
    assert "model sonnet ran as claude-sonnet-5-5" in summary.outcome.validation.checks_passed
    detail = next(s.detail for s in summary.steps if s.id == "fix")
    assert detail == "2 cycle(s); checks pass after escalating to model sonnet and effort high"


def test_no_escalation_without_a_round_left(env: Env) -> None:
    env.register(flow(RUN, SAME_FAILURE, ESCALATING_FIX, budgets={"max_refinement_cycles": 1}))
    summary = env.start()

    assert len(env.fake.calls()) == 2
    assert env.steps(summary.task.id)["fix"].output["escalated"] is False


def test_an_escalation_the_runtime_refuses_is_reported_before_running(env: Env) -> None:
    bad = {**FIX, "escalate": {"effort": "ultra"}}
    env.register(flow(RUN, CHECK, bad))
    _, _, issues = env.workflows.check("test.flow", runtime="claude-cli")
    assert any(i.startswith("step fix cannot escalate on claude-cli:") for i in issues), issues
    with pytest.raises(ValidationError, match="cannot escalate"):
        env.start()
    assert env.fake.calls() == []
