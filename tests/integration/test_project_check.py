"""A project's own check: DevFlow runs it after the work and drives bounded fixes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.chat.service import ChatService, PreparedTurn
from devflow.config.settings import PlanningSettings
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import TaskState, ValidationStatus
from devflow.errors import ValidationError
from devflow.orchestrator.planner import ensure_plan, plan_id
from devflow.orchestrator.workflow_runner import WorkflowExecutor
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD, Env
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_workflow_runner import HAS_OK, structured


def _env(home: Path, fake: FakeClaude, tmp_path: Path, writes: dict[str, object]) -> Env:
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    env = Env(home, fake, good, FAKE_CLAUDE_WRITES=json.dumps(writes))
    context = ContextBuilder(env.ctx.db, env.ctx.settings.context)
    workflows = WorkflowExecutor(env.ctx.db, env.ctx.tasks, env.runner, env.ctx.approvals, context)
    env.chat = ChatService(
        env.ctx.db,
        env.ctx.tasks,
        env.runner,
        context,
        workflows=workflows,
        planning=PlanningSettings(fix_cycles=1),
    )
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    with env.ctx.db.transaction() as conn:
        project = projects_repo.create(conn, name="game", root_path=str(work))
        projects_repo.set_check(conn, project.id, HAS_OK, timeout_seconds=30)
    return env


def _turn(env: Env, text: str = "make ok.txt") -> PreparedTurn:
    conv = env.chat.create_conversation(project="game")
    turn = env.chat.submit(conv.id, text, runtime="claude-cli")
    assert isinstance(turn, PreparedTurn)
    return turn


def test_check_passes_after_the_work(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> None:
    env = _env(home, fake_claude, tmp_path, {"1": {"ok.txt": "x"}})
    turn = env.chat.execute(_turn(env))

    assert turn.task.state == TaskState.COMPLETED and turn.workflow is not None
    statuses = {s.id: s.status for s in turn.workflow.steps}
    assert statuses == {"work": "completed", "project_check": "completed", "fix": "skipped"}
    assert turn.workflow.outcome is not None
    passed = turn.workflow.outcome.validation.checks_passed
    assert any(p.startswith("DevFlow check project_check:") for p in passed)
    (call,) = env.fake.calls()
    assert "DevFlow runs these checks itself afterwards" in str(call["stdin"])
    assert Path(str(call["cwd"])) == tmp_path / "work"


def test_a_failed_check_is_fixed_in_the_same_session(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, {"2": {"ok.txt": "x"}})
    turn = env.chat.execute(_turn(env))

    assert turn.task.state == TaskState.COMPLETED, turn.workflow
    first, fix = env.fake.calls()
    assert "--resume" not in first["argv"]  # type: ignore[operator]
    assert "--resume" in fix["argv"]  # type: ignore[operator]
    assert "DevFlow ran these checks and they failed" in str(fix["stdin"])


def test_a_check_that_keeps_failing_fails_the_task(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, {})
    turn = env.chat.execute(_turn(env))

    assert turn.task.state == TaskState.FAILED
    assert len(env.fake.calls()) == 2  # the work and one fix (fix_cycles = 1)
    outcome = env.ctx.tasks.outcome(turn.task.id)
    assert outcome is not None and outcome.validation.status == ValidationStatus.FAILED
    assert any("project_check" in f for f in outcome.validation.checks_failed)


def test_a_changed_check_makes_a_new_plan_version(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, {})
    task = _turn(env).task
    first, _ = ensure_plan(env.ctx.db, env.ctx.tasks, task.id, stepwise=False)
    again, _ = ensure_plan(env.ctx.db, env.ctx.tasks, task.id, stepwise=False)
    assert first is not None and again is not None and first.id == again.id
    with env.ctx.db.transaction() as conn:
        projects_repo.set_check(conn, task.project_id or "", ["true"], timeout_seconds=5)
    changed, _ = ensure_plan(env.ctx.db, env.ctx.tasks, task.id, stepwise=False)
    assert changed is not None and changed.version == 2
    assert changed.workflow_id == plan_id(task.id)


def test_set_check_refuses_bad_values(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> None:
    env = _env(home, fake_claude, tmp_path, {})
    with env.ctx.db.transaction() as conn:
        project = projects_repo.find(conn, "game")
        with pytest.raises(ValidationError, match="program name"):
            projects_repo.set_check(conn, project.id, [" "])
        with pytest.raises(ValidationError, match="timeout"):
            projects_repo.set_check(conn, project.id, ["true"], timeout_seconds=0)
        with pytest.raises(ValidationError, match="check name"):
            projects_repo.set_check(conn, project.id, ["true"], name="Bad Name")
        two = projects_repo.set_check(conn, project.id, ["true"], name="lint")
        assert [c.name for c in two.checks] == ["check", "lint"]
        replaced = projects_repo.set_check(conn, project.id, ["false"], name="check")
        assert [c.command for c in replaced.checks] == [["false"], ["true"]]  # in place
        one = projects_repo.clear_checks(conn, project.id, "check")
        assert [c.name for c in one.checks] == ["lint"]
        cleared = projects_repo.clear_checks(conn, project.id)
    assert cleared.checks == []


def test_cli_set_check_then_run(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    _use(monkeypatch, configured, good, FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "x"}}))
    work = tmp_path / "work"
    work.mkdir()
    assert run(capsys, "project", "add", "game", "--path", str(work))[0] == 0
    code, out, err = run(capsys, "project", "set-check", "game", "--timeout", "30", "--", *HAS_OK)
    assert code == 0, err
    assert "DevFlow runs in the project folder: check:" in out and "(timeout 30s)" in out
    code, out, _ = run(capsys, "project", "show", "game")
    assert "import pathlib" in out

    code, out, err = run(capsys, "run", "make ok.txt", "--project", "game")
    assert code == 0, out + err
    assert "completed    project_check" in out and "passed: DevFlow check project_check" in out

    assert run(capsys, "project", "clear-check", "game")[0] == 0
    code, out, _ = run(capsys, "project", "show", "game", "--json")
    assert json.loads(out)["checks"] == []


def test_named_checks_run_after_the_work_and_one_fix_handles_both(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    # ok.txt exists from the work; lint.txt only after the fix.
    env = _env(home, fake_claude, tmp_path, {"1": {"ok.txt": "x"}, "2": {"lint.txt": "x"}})
    has_lint = [*HAS_OK[:2], HAS_OK[2].replace("ok.txt", "lint.txt")]
    with env.ctx.db.transaction() as conn:
        project = projects_repo.find(conn, "game")
        projects_repo.set_check(conn, project.id, has_lint, timeout_seconds=30, name="lint")
    turn = env.chat.execute(_turn(env))

    assert turn.task.state == TaskState.COMPLETED, turn.workflow
    assert turn.workflow is not None
    # A re-check after the fix is listed after the first, failed run.
    assert [(s.id, s.status) for s in turn.workflow.steps] == [
        ("work", "completed"),
        ("project_check", "completed"),
        ("check_lint", "failed"),
        ("check_lint", "completed"),
        ("fix", "completed"),
    ]
    _, fix = env.fake.calls()
    assert "--resume" in fix["argv"]  # type: ignore[operator]
    assert (
        "lint.txt" in str(fix["stdin"])
        and "ok.txt" not in str(fix["stdin"]).split("DevFlow ran these checks and they failed")[1]
    )
    assert turn.workflow.outcome is not None
    passed = turn.workflow.outcome.validation.checks_passed
    assert any(p.startswith("DevFlow check check_lint:") for p in passed)


def test_migration_moves_the_single_check(tmp_path: Path) -> None:
    from devflow.storage.db import Database

    db = Database(tmp_path / "old.db")
    db.migrate(target=8)
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO projects (id, name, check_command_json, check_timeout_seconds, "
            "created_at, updated_at) VALUES ('prj_1', 'old', '[\"make\", \"test\"]', 42, "
            "'2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
    db.migrate()
    with db.read() as conn:
        project = projects_repo.get(conn, "prj_1")
    assert [(c.name, c.command, c.timeout_seconds) for c in project.checks] == [
        ("check", ["make", "test"], 42)
    ]


def test_cli_named_checks(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    assert run(capsys, "init")[0] == 0
    assert run(capsys, "project", "add", "game", "--path", str(work))[0] == 0
    code, out, err = run(capsys, "project", "set-check", "game", "--name", "style", "--", "true")
    assert code == 0, err
    code, out, err = run(
        capsys, "project", "set-check", "game", "--name", "lint", "--timeout", "9", "--", "false"
    )
    assert code == 0, err
    assert "style: `true` (timeout 600s); lint: `false` (timeout 9s)" in out
    assert "not found on this machine" not in out
    code, out, err = run(
        capsys, "project", "set-check", "game", "--name", "x", "--", "devflow-test-no-such-tool"
    )
    assert code == 0, err
    assert "note: devflow-test-no-such-tool is not found on this machine" in out
    assert run(capsys, "project", "clear-check", "game", "--name", "x")[0] == 0
    code, out, _ = run(capsys, "project", "show", "game")
    assert "style: `true`" in out and "lint: `false`" in out
    code, out, err = run(capsys, "project", "clear-check", "game", "--name", "style")
    assert code == 0 and "check style removed; still runs lint: `false`" in out
    code, _, err = run(capsys, "project", "clear-check", "game", "--name", "nope")
    assert code != 0 and "no check named 'nope'" in err
    code, _, err = run(capsys, "project", "set-check", "game", "--name", "Bad!", "--", "true")
    assert code != 0 and "check name" in err
    assert run(capsys, "project", "clear-check", "game")[0] == 0
    code, out, _ = run(capsys, "project", "show", "game", "--json")
    assert json.loads(out)["checks"] == []
