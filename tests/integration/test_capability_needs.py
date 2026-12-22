"""Capability needs from interpretation to the run prompt and `task needs` (SKL-002, SKL-003)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from devflow.app_context import open_app
from devflow.capabilities.needs import NEEDS_EVENT
from devflow.capabilities.service import CapabilityService
from devflow.domain.enums import TaskState
from devflow.orchestrator.interpreter import plan_message
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import FakeClaude
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_interpreter import _ctx, _fixture

NEEDS = [
    {"kind": "program", "name": "rojo", "why": "build the place file"},
    {"kind": "program", "name": "selene-not-installed", "why": "lint the scripts"},
    {"kind": "mcp_server", "name": "studio", "why": "check the place in Studio"},
    {"kind": "modality", "name": "audio_input", "why": "match the music", "required": False},
]
BRIEF = {
    "summary": "Build the place with Rojo and check it in Studio.",
    "domain": "code",
    "complexity": "low",
    "explicit_requirements": ["build the place"],
    "inferred_assumptions": [],
    "blocking_questions": [],
    "acceptance_criteria": ["the place builds"],
    "capability_needs": NEEDS,
}
SERVERS = {"mcpServers": {"studio": {"command": "studio-mcp", "args": []}}}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    tools = tmp_path / "tools"
    tools.mkdir()
    rojo = tools / ("rojo.exe" if os.name == "nt" else "rojo")
    rojo.write_text("#!/bin/sh\nexit 0\n")
    rojo.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    root = tmp_path / "game"
    root.mkdir()
    (root / ".mcp.json").write_text(json.dumps(SERVERS))
    return root


def test_needs_are_checked_reported_and_passed_to_the_run(
    home: Path, fake_claude: FakeClaude, tmp_path: Path, project: Path
) -> None:
    ctx, runner = _ctx(home, fake_claude, _fixture(tmp_path, BRIEF))
    with ctx.db.transaction() as conn:
        projects_repo.create(conn, name="game", root_path=str(project))
    CapabilityService(ctx.db).scan("game")
    task = ctx.tasks.submit("build the place and check it in Studio", project="game")
    summary = runner.interpret_task(task.id, runtime="claude-cli")

    assert summary.brief is not None
    status = {n.name: n.status for n in summary.brief.capability_needs}
    assert status == {
        "rojo": "available",
        "selene-not-installed": "missing",
        "studio": "needs_approval",
        "audio_input": "missing",
    }
    assert ctx.tasks.get(task.id).brief == summary.brief  # stored with the checks
    (event,) = [e for e in ctx.tasks.events(task.id) if e.kind == NEEDS_EVENT]
    assert event.payload["missing_required"] == 1
    text = plan_message(summary.brief)
    assert "- selene-not-installed [program] missing" in text
    assert "(needed for: lint the scripts)" in text and "Available: rojo" in text

    # Approving the server before the run: the prompt is checked again, not copied.
    (cap,) = CapabilityService(ctx.db).list_capabilities(project="game")
    CapabilityService(ctx.db).approve(cap.id)
    outcome = {"response": "Built.", "summary": "Built the place."}
    _, runner2 = _ctx(home, fake_claude, _fixture(tmp_path, outcome, "run.jsonl"))
    result = runner2.run_task(task.id, runtime="claude-cli")
    assert result.task.state == TaskState.COMPLETED
    stdin = str(fake_claude.calls()[-1]["stdin"])
    assert "# Capabilities this task needs that DevFlow could not confirm" in stdin
    assert "selene-not-installed [program] missing" in stdin
    assert "studio [mcp server]" not in stdin and "rojo [program]" not in stdin
    assert "audio_input [modality, recommended] missing" in stdin


def test_task_needs_rechecks_from_the_cli(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    project: Path,
) -> None:
    assert run(capsys, "project", "add", "game", "--path", str(project))[0] == 0
    assert run(capsys, "capability", "scan", "game")[0] == 0
    code, out, _ = run(capsys, "task", "submit", "build it", "--project", "game", "--json")
    task_id = json.loads(out)["id"]
    code, _, err = run(capsys, "task", "needs", task_id)
    assert code != 0 and "has no brief; interpret it first" in err

    _use(monkeypatch, configured, _fixture(tmp_path, BRIEF))
    code, out, _ = run(capsys, "task", "interpret", task_id)
    assert code == 0
    assert "Not available for this task:" in out and "needs your approval" in out

    ctx = open_app(None)
    (cap,) = CapabilityService(ctx.db).list_capabilities(project="game")
    CapabilityService(ctx.db).approve(cap.id)
    code, out, _ = run(capsys, "task", "needs", task_id, "--json")
    assert code == 0
    data = json.loads(out)
    assert data["runtime"] == "claude-cli"
    assert {n["name"]: n["status"] for n in data["needs"]}["studio"] == "available"
    code, out, _ = run(capsys, "task", "needs", task_id)
    assert code == 0 and "- studio [mcp server] available" in out
