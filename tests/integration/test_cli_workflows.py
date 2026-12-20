"""`devflow workflow check|run|resume|steps` against the fake CLI and real check commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from tests.conftest import REPO_ROOT, FakeClaude
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_workflow_runner import CHECK, FIX, RUN, flow, structured


def _register(capsys: pytest.CaptureFixture[str], tmp_path: Path, data: dict[str, object]) -> None:
    path = tmp_path / "flow.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    code, _, err = run(capsys, "workflow", "register", str(path))
    assert code == 0, err


def test_check_explains_why_the_example_cannot_run(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
) -> None:
    example = REPO_ROOT / "examples/workflows/roblox.organic_character.yaml"
    assert run(capsys, "workflow", "register", str(example))[0] == 0
    code, out, _ = run(capsys, "workflow", "check", "roblox.organic_character")
    assert code == 1
    assert "cannot run yet" in out and "integration 'maya' is not available" in out


def test_run_with_refinement_then_steps(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl")
    _use(monkeypatch, configured, good, FAKE_CLAUDE_WRITES=json.dumps({"2": {"ok.txt": "x"}}))
    _register(capsys, tmp_path, flow(RUN, CHECK, FIX))
    work = tmp_path / "work"
    work.mkdir()

    code, out, _ = run(capsys, "workflow", "check", "test.flow")
    assert code == 0 and "can run on claude-cli" in out
    code, out, err = run(
        capsys, "workflow", "run", "test.flow", "make ok.txt", "--cwd", str(work), "--quiet"
    )
    assert code == 0, out + err
    assert "failed       has_ok" in out and "re-run: has_ok" in out
    assert "passed: DevFlow check has_ok" in out
    task_id = out.split("task      ")[1].split()[0]

    code, out, _ = run(capsys, "workflow", "steps", task_id)
    assert code == 0 and "build" in out and "fix" in out and "completed" in out
    code, out, _ = run(capsys, "workflow", "steps", task_id, "--json")
    data = json.loads(out)
    assert data["workflow"]["workflow_id"] == "test.flow"
    # Ordered by last start: the check re-ran after the refinement.
    assert [s["step_key"] for s in data["steps"]] == ["wf.build", "wf.fix", "wf.has_ok"]


def test_gate_exits_75_then_resume_completes(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl")
    _use(monkeypatch, configured, good, FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "x"}}))
    gate = {"id": "go", "type": "human_approval", "prompt": "Go?"}
    _register(capsys, tmp_path, flow(gate, {**RUN, "depends_on": ["go"]}, CHECK))
    work = tmp_path / "work"
    work.mkdir()

    code, out, _ = run(capsys, "workflow", "run", "test.flow", "x", "--cwd", str(work), "--quiet")
    assert code == 75 and "devflow workflow resume" in out
    task_id = out.split("task      ")[1].split()[0]
    approval_id = out.split("approval  ")[1].split(":")[0]
    code, _, err = run(capsys, "task", "resume", task_id)
    assert code != 0 and "workflow resume" in err
    assert run(capsys, "approvals", "approve", approval_id)[0] == 0
    code, out, _ = run(capsys, "workflow", "resume", task_id, "--quiet")
    assert code == 0 and "completed" in out
    assert len(configured.calls()) == 1
