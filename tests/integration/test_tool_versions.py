"""Check programs' versions recorded with each check (EXP-001)."""

from __future__ import annotations

import sys
from pathlib import Path

from devflow.capabilities.programs import program_version
from devflow.domain.enums import TaskState
from tests.conftest import FakeClaude
from tests.integration.test_workflow_runner import CHECK, RUN, Env, flow


def test_only_known_programs_are_asked(tmp_path: Path) -> None:
    assert (program_version(sys.executable, tmp_path) or "").startswith("Python 3.")
    script = tmp_path / "check.sh"
    marker = tmp_path / "ran"
    script.write_text(f"#!/bin/sh\ntouch {marker}\n")
    script.chmod(0o755)
    assert program_version("./check.sh", tmp_path) is None
    assert not marker.exists()  # a project's own script is never run to ask
    assert program_version("devflow-test-missing-tool", tmp_path) is None
    assert program_version("pythonic-linter", tmp_path) is None


def test_the_version_goes_with_the_check(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, tmp_path)
    script = env.workdir / "check.sh"
    script.write_text("#!/bin/sh\nexit 0\n")
    script.chmod(0o755)
    own = {"id": "own", "type": "deterministic_validation", "depends_on": ["build"]}
    env.register(flow(RUN, CHECK, {**own, "command": ["./check.sh"]}))
    (env.workdir / "ok.txt").write_text("ok")
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    steps = env.steps(summary.task.id)
    assert steps["has_ok"].output["tool_version"].startswith("Python 3.")
    assert "tool_version" not in steps["own"].output
    passed = env.ctx.tasks.outcome(summary.task.id).validation.checks_passed  # type: ignore[union-attr]
    assert any(line.startswith("DevFlow check has_ok:") and "[Python 3." in line for line in passed)
    events = [e.payload for e in env.ctx.tasks.events(summary.task.id) if e.kind == "workflow.step"]
    assert next(p for p in events if p["step"] == "has_ok")["tool_version"].startswith("Python")
