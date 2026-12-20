"""Intent interpretation with the fake Claude CLI (spec 5.2, INT-001..INT-008)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings
from devflow.domain.enums import SessionState, TaskState, ValidationStatus
from devflow.errors import InvalidTransitionError
from devflow.orchestrator.interpreter import (
    BRIEF_SCHEMA,
    READ_ONLY_TOOLS,
    brief_section,
    parse_brief,
    questions_message,
)
from devflow.orchestrator.runner import ExecutionRunner
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import sessions as sessions_repo
from tests.conftest import CLAUDE_FIXTURES, FakeClaude

BRIEF = {
    "summary": "Make a low-poly dog in meshed studs style.",
    "domain": "3D_Art",
    "intended_output": "an FBX model",
    "style": "meshed studs",
    "complexity": "medium",
    "constraints": ["under 2,000 triangles"],
    "likely_tools": ["Maya"],
    "explicit_requirements": ["low-poly dog", "meshed studs style"],
    "inferred_assumptions": ["quad topology", "quad topology"],
    "blocking_questions": [],
    "acceptance_criteria": ["triangle count under 2,000", "studs visible on the back"],
    "subtasks": [
        {"key": "s1", "title": "Block out the body"},
        {"key": "s2", "title": "Add studs", "depends_on": ["s1", "s9"]},
        {"key": "s2", "title": "duplicate key"},
        {"key": "s3", "title": "Export", "depends_on": ["s4"]},
    ],
}


def _fixture(tmp_path: Path, structured: object, name: str = "brief.jsonl") -> str:
    lines = (CLAUDE_FIXTURES / "structured_success.jsonl").read_text().splitlines()
    result = json.loads(lines[-1])
    result["structured_output"] = structured
    path = tmp_path / name
    path.write_text("\n".join([*lines[:-1], json.dumps(result)]) + "\n")
    return str(path)


def _ctx(home: Path, fake: FakeClaude, fixture: str) -> tuple[AppContext, ExecutionRunner]:
    ctx, _, _ = initialize(home)
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake.path)), base_env=fake.env(fixture)
    )
    runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([adapter]))
    return ctx, runner


def test_parse_brief_checks_everything() -> None:
    brief, warnings = parse_brief(BRIEF, source="test")
    assert brief is not None
    assert brief.domain == "3d_art"
    assert brief.inferred_assumptions == ["quad topology"]
    assert [s.key for s in brief.subtasks] == ["s1", "s2", "s3"]
    assert brief.subtasks[1].depends_on == ["s1"]
    assert brief.subtasks[2].depends_on == []
    assert any("s9" in w for w in warnings) and any("s4" in w for w in warnings)
    assert any("unique key" in w for w in warnings)

    assert parse_brief(None, source="x") == (None, ["the runtime returned no structured brief"])
    assert parse_brief({"summary": " "}, source="x")[0] is None
    odd, notes = parse_brief({"summary": "s", "complexity": "huge", "subtasks": "no"}, source="x")
    assert odd is not None and odd.complexity is None and odd.subtasks == []
    assert any("huge" in n for n in notes)
    secret = "sk-ant-api03-" + "K" * 30
    redacted, _ = parse_brief({"summary": f"use {secret}"}, source="x")
    assert redacted is not None and secret not in redacted.summary

    text = brief_section(brief)
    assert "Requirements stated by the user:\n- low-poly dog" in text
    assert "Assumptions (inferred, not stated by the user):\n- quad topology" in text
    assert "- s2: Add studs (after s1)" in text


def test_interpret_records_a_brief_read_only(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    ctx, runner = _ctx(home, fake_claude, _fixture(tmp_path, BRIEF))
    task = ctx.tasks.submit("make a low-poly dog in meshed studs style")
    summary = runner.interpret_task(task.id, runtime="claude-cli", model="haiku", effort="low")

    assert summary.task.state == TaskState.PLANNING
    assert summary.brief is not None and summary.task.brief == summary.brief
    assert summary.brief.source == "claude-cli (claude-haiku-5-5)"
    argv = fake_claude.calls()[0]["argv"]
    assert isinstance(argv, list)
    assert argv[argv.index("--tools") + 1] == ",".join(READ_ONLY_TOOLS)
    assert json.loads(argv[argv.index("--json-schema") + 1]) == BRIEF_SCHEMA
    assert "intent interpreter" in argv[argv.index("--append-system-prompt") + 1]
    with ctx.db.read() as conn:
        (session,) = sessions_repo.list_for_task(conn, task.id)
    assert session.metadata["purpose"] == "interpret"
    assert session.state == SessionState.COMPLETED
    kinds = [e.kind for e in ctx.tasks.events(task.id)]
    assert "task.brief" in kinds and "session.cleanup" in kinds
    with pytest.raises(InvalidTransitionError):
        runner.interpret_task(task.id, runtime="claude-cli")


def test_brief_feeds_the_run_and_its_validation(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    ctx, runner = _ctx(home, fake_claude, _fixture(tmp_path, BRIEF))
    task = ctx.tasks.submit("make a low-poly dog")
    runner.interpret_task(task.id, runtime="claude-cli")
    outcome_data = {"response": "Done.", "summary": "Made the dog."}
    _, runner2 = _ctx(home, fake_claude, _fixture(tmp_path, outcome_data, "run.jsonl"))
    run = runner2.run_task(task.id, runtime="claude-cli")
    assert run.task.state == TaskState.COMPLETED
    stdin = str(fake_claude.calls()[-1]["stdin"])
    assert "# Task brief" in stdin and "studs visible on the back" in stdin
    assert stdin.rstrip().endswith("make a low-poly dog")
    assert "--tools" not in fake_claude.calls()[-1]["argv"]  # type: ignore[operator]
    outcome = run.outcome
    assert outcome is not None and outcome.validation.status == ValidationStatus.PARTIAL
    assert (
        "acceptance criterion (not checked by DevFlow): studs visible on the back"
        in outcome.validation.unverified
    )


def test_unusable_brief_still_reaches_planning(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    ctx, runner = _ctx(home, fake_claude, _fixture(tmp_path, {"domain": "code"}))
    task = ctx.tasks.submit("do it")
    summary = runner.interpret_task(task.id, runtime="claude-cli")
    assert summary.brief is None and summary.task.state == TaskState.PLANNING
    assert summary.warnings == ["the brief has no summary"]
    failed = [e for e in ctx.tasks.events(task.id) if e.kind == "interpretation.failed"]
    assert failed[0].payload["reasons"] == ["the brief has no summary"]


def test_questions_message_lists_questions_and_assumptions() -> None:
    brief, _ = parse_brief(
        {**BRIEF, "blocking_questions": ["Which engine version?"]}, source="test"
    )
    assert brief is not None
    text = questions_message(brief)
    assert "- Which engine version?" in text and "- quad topology" in text
