"""Repeated check failures across a project's tasks become reviewable candidates (EXP-005)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from devflow.context.builder import ContextBuilder
from devflow.domain.enums import KnowledgeStatus, TaskState
from devflow.experience.service import ExperienceService
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import FakeClaude
from tests.integration.test_workflow_runner import RUN, Env, flow

UNDEFINED = "error[undefined_variable]: `foo` is not defined"
LINT = [
    sys.executable,
    "-c",
    "import pathlib,sys; ok=pathlib.Path('ok.txt').exists();"
    f" print('' if ok else '{UNDEFINED}'); sys.exit(0 if ok else 1)",
]
LINT_TEXT = " ".join(LINT)
CHECK = {"id": "lint", "type": "deterministic_validation", "depends_on": ["build"], "command": LINT}
FIX = {
    "id": "fix",
    "type": "conditional_refinement",
    "depends_on": ["lint"],
    "condition": {"step": "lint", "status": ["failed"]},
}


class PatternEnv(Env):
    def use(self, **kw: str) -> None:
        super().use(**kw)
        self.experience = ExperienceService(self.ctx.db)
        self.workflows.failure_patterns = self.experience.note_failure_patterns

    def records(self) -> list[Any]:
        return self.experience.list_records()

    def events(self, task_id: str, kind: str) -> list[dict[str, Any]]:
        return [e.payload for e in self.ctx.tasks.events(task_id) if e.kind == kind]


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> PatternEnv:
    e = PatternEnv(home, fake_claude, tmp_path)
    with e.ctx.db.transaction() as conn:
        projects_repo.create(conn, name="game", root_path=str(e.workdir))
        projects_repo.create(conn, name="other", root_path=str(e.workdir))
    e.register(flow(RUN, CHECK))
    return e


def _fail(env: PatternEnv, project: str = "game") -> str:
    summary = env.start(project=project)
    assert summary.task.state == TaskState.FAILED
    return summary.task.id


def test_check_events_record_the_command_and_the_failure(env: PatternEnv) -> None:
    task_id = _fail(env)

    (lint,) = [p for p in env.events(task_id, "workflow.step") if p["step"] == "lint"]
    assert lint["command"] == LINT_TEXT
    assert lint["exit_code"] == 1 and lint["failure"] == UNDEFINED
    assert env.records() == []  # one task is not a pattern
    assert env.events(task_id, "learning.patterns") == []


def test_the_same_failure_in_two_tasks_proposes_one_candidate(env: PatternEnv) -> None:
    first, second = _fail(env), _fail(env)

    (record,) = env.records()
    assert record.kind == "failure_pattern" and record.status == KnowledgeStatus.CANDIDATE
    assert record.statement == (
        f"The check `{LINT_TEXT}` failed the same way in 2 tasks of this project: "
        f"{UNDEFINED}. No fix round corrected it."
    )
    assert [e.split(" ")[0] for e in record.evidence] == [first, second]
    assert record.provenance["tasks"] == [first, second]
    assert record.provenance["pattern_key"] == "error[undefined_variable]"
    assert record.provenance["fixed_in"] == []
    assert record.confidence == 0.6
    assert env.events(second, "learning.patterns") == [
        {"created": [record.id], "updated": [], "declined": []}
    ]


def test_a_later_task_extends_the_candidate_and_counts_its_fix(env: PatternEnv) -> None:
    first, second = _fail(env), _fail(env)
    (candidate,) = env.records()
    # The third task's fix round (the fourth runtime call) makes the check pass.
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"4": {"ok.txt": "x"}}))
    env.register({**flow(RUN, CHECK, FIX), "version": 2})
    third = env.start(project="game")
    assert third.task.state == TaskState.COMPLETED

    (record,) = env.records()
    assert record.id == candidate.id and record.status == KnowledgeStatus.CANDIDATE
    assert "in 3 tasks" in record.statement
    assert record.statement.endswith("A DevFlow fix round corrected it in 1 of them.")
    assert record.provenance["tasks"] == [first, second, third.task.id]
    assert record.provenance["fixed_in"] == [third.task.id]
    assert record.evidence[-1].endswith("; a fix round corrected it")
    assert record.confidence == 0.75


def test_a_rejected_pattern_is_not_proposed_again(env: PatternEnv) -> None:
    _fail(env), _fail(env)
    (candidate,) = env.records()
    env.experience.reject(candidate.id, reason="known, being fixed upstream")
    third = _fail(env)

    (record,) = env.records()
    assert record.id == candidate.id and record.status == KnowledgeStatus.REJECTED
    assert len(record.evidence) == 2
    assert env.events(third, "learning.patterns") == [
        {"created": [], "updated": [], "declined": [candidate.id]}
    ]


def test_a_validated_pattern_is_shown_with_the_checks_and_keeps_its_text(
    env: PatternEnv,
) -> None:
    _fail(env), _fail(env)
    (candidate,) = env.records()
    env.experience.promote(candidate.id)
    _fail(env)

    stdin = str(env.fake.calls()[-1]["stdin"])
    assert "have failed the same way before (validated by the user)" in stdin
    assert f"- {candidate.statement}" in stdin
    (record,) = env.records()
    assert record.statement == candidate.statement  # the approved text is not rewritten
    assert len(record.evidence) == 3 and len(record.provenance["tasks"]) == 3
    # Not repeated in the general knowledge section, which is for lessons, not checks.
    with env.ctx.db.read() as conn:
        project_id = projects_repo.find(conn, "game").id
    pack = ContextBuilder(env.ctx.db, env.ctx.settings.context).build(
        "foo is not defined undefined variable", project_id=project_id, conversation_id=None
    )
    assert candidate.statement not in pack.text
    assert all(candidate.id not in s.items for s in pack.sections)


def test_failures_in_another_project_do_not_count(env: PatternEnv) -> None:
    _fail(env, "game"), _fail(env, "other")

    assert env.records() == []


def test_the_validated_pattern_of_another_check_is_not_shown(env: PatternEnv) -> None:
    _fail(env), _fail(env)
    (candidate,) = env.records()
    env.experience.promote(candidate.id)
    other = {**CHECK, "command": [sys.executable, "-c", "import sys; sys.exit(3)"]}
    env.register({**flow(RUN, other), "version": 2})
    _fail(env)

    assert "have failed the same way before" not in str(env.fake.calls()[-1]["stdin"])


def test_the_app_wires_the_detector(home: Path) -> None:
    from devflow.app_context import initialize

    ctx = initialize(home)[0]
    hook = ctx.workflows.failure_patterns
    assert hook is not None and hook.__self__ is ctx.experience  # type: ignore[attr-defined]
