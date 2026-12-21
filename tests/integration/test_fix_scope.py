"""Fix rounds limited to the task's files unless the user allows more (spec Phase 8 M8d)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.domain.enums import StepState, TaskState
from devflow.domain.workflow import parse_workflow
from devflow.errors import ValidationError
from devflow.orchestrator.workflow_runner import SCOPE_EVENT
from tests.conftest import FakeClaude
from tests.integration.test_changes import _repo
from tests.integration.test_workflow_runner import CHECK, FIX, RUN, Env, flow


@pytest.fixture
def repo_env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    _repo(tmp_path / "work")  # Env runs in tmp_path / "work": now a git work tree
    return Env(home, fake_claude, tmp_path)


def _run(
    env: Env,
    writes: dict[str, dict[str, str]],
    fix: dict[str, object] = FIX,
    setting: str = "task_files",
) -> object:
    env.use(FAKE_CLAUDE_WRITES=json.dumps(writes))  # builds a new executor
    env.workflows.fix_scope = setting  # type: ignore[assignment]
    env.register(flow(RUN, CHECK, dict(fix)))
    return env.start()


def test_a_fix_may_change_the_task_files_and_add_new_ones(repo_env: Env) -> None:
    writes = {"1": {"first.txt": "1\n"}, "2": {"first.txt": "2\n", "ok.txt": "ok"}}
    summary = _run(repo_env, writes)

    assert summary.task.state == TaskState.COMPLETED  # type: ignore[attr-defined]
    stdin = str(repo_env.fake.calls()[1]["stdin"])
    assert "Change only the files this task already changed, or add new files" in stdin
    assert "- first.txt" in stdin
    assert not repo_env.ctx.tasks.has_event(summary.task.id, SCOPE_EVENT)  # type: ignore[attr-defined]


def test_a_fix_that_changes_another_file_stops_the_run(repo_env: Env) -> None:
    writes = {"1": {"first.txt": "1\n"}, "2": {"existing.txt": "edited\n", "ok.txt": "ok"}}
    summary = _run(repo_env, writes)
    task_id = summary.task.id  # type: ignore[attr-defined]

    assert summary.task.state == TaskState.FAILED  # type: ignore[attr-defined]
    fix = repo_env.steps(task_id)["fix"]
    assert fix.state == StepState.FAILED and fix.output["cycles"] == 1
    detail = next(s.detail for s in summary.steps if s.id == "fix")  # type: ignore[attr-defined]
    assert "outside the task's files (existing.txt)" in detail
    assert f"devflow task changes {task_id}" in detail
    events = [e.payload for e in repo_env.ctx.tasks.events(task_id) if e.kind == SCOPE_EVENT]
    assert events == [{"step": "fix", "cycle": 1, "outside": ["existing.txt"]}]
    # Nothing is reverted: the user reviews the change.
    assert (repo_env.workdir / "existing.txt").read_text() == "edited\n"


def test_fix_scope_any_on_the_step_allows_other_files(repo_env: Env) -> None:
    writes = {"1": {"first.txt": "1\n"}, "2": {"existing.txt": "edited\n", "ok.txt": "ok"}}
    summary = _run(repo_env, writes, {**FIX, "fix_scope": "any"})

    assert summary.task.state == TaskState.COMPLETED  # type: ignore[attr-defined]
    assert "Change only the files" not in str(repo_env.fake.calls()[1]["stdin"])


def test_the_setting_decides_when_the_step_does_not(repo_env: Env) -> None:
    writes = {"1": {"first.txt": "1\n"}, "2": {"existing.txt": "edited\n", "ok.txt": "ok"}}
    summary = _run(repo_env, writes, setting="any")
    assert summary.task.state == TaskState.COMPLETED  # type: ignore[attr-defined]


def test_no_fix_round_when_the_task_changed_no_files(repo_env: Env) -> None:
    summary = _run(repo_env, {})

    assert summary.task.state == TaskState.FAILED  # type: ignore[attr-defined]
    assert len(repo_env.fake.calls()) == 1
    detail = next(s.detail for s in summary.steps if s.id == "fix")  # type: ignore[attr-defined]
    assert "changed no files" in detail and 'fix_scope = "any"' in detail


def test_outside_a_git_work_tree_fixes_are_not_limited(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, tmp_path)  # plain folder: no snapshots
    (env.workdir / "existing.txt").write_text("old\n")
    summary = _run(env, {"1": {"first.txt": "1\n"}, "2": {"existing.txt": "x", "ok.txt": "ok"}})
    assert summary.task.state == TaskState.COMPLETED  # type: ignore[attr-defined]
    assert "Change only the files" not in str(env.fake.calls()[1]["stdin"])


def test_only_refinement_steps_take_a_fix_scope() -> None:
    with pytest.raises(ValidationError, match="only conditional_refinement steps have fix_scope"):
        parse_workflow(flow({**RUN, "fix_scope": "any"}, CHECK, FIX))
