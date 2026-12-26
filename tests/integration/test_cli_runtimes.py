"""`devflow runtimes`, `devflow run`, and `devflow task resume` with the fake CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from devflow.cli.main import main
from tests.conftest import FakeClaude


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


@pytest.fixture
def configured(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    fake_claude: FakeClaude,
) -> FakeClaude:
    assert run(capsys, "init")[0] == 0
    monkeypatch.setenv("DEVFLOW_CLAUDE_EXECUTABLE", str(fake_claude.path))
    for key, value in fake_claude.env().items():
        monkeypatch.setenv(key, value)
    return fake_claude


def _use(monkeypatch: pytest.MonkeyPatch, fake: FakeClaude, fixture: str, **kw: object) -> None:
    for key, value in fake.env(fixture, **kw).items():  # type: ignore[arg-type]
        monkeypatch.setenv(key, value)


def test_runtimes_list_and_show(capsys: pytest.CaptureFixture[str], configured: FakeClaude) -> None:
    code, out, _ = run(capsys, "runtimes", "list", "--json")
    assert code == 0
    statuses = json.loads(out)
    assert statuses[0]["name"] == "claude-cli" and statuses[0]["available"] is True
    code, out, _ = run(capsys, "runtimes", "show", "claude-cli")
    assert code == 0 and "deny_and_resume" in out and "2.1.353" in out
    code, out, _ = run(capsys, "runtimes", "models")
    assert code == 0 and "opusplan" in out and "xhigh" in out
    code, _, err = run(capsys, "runtimes", "show", "nope")
    assert code == 4 and "not configured" in err


def test_run_rejects_bad_options_before_creating_a_task(
    capsys: pytest.CaptureFixture[str], configured: FakeClaude
) -> None:
    code, _, err = run(capsys, "run", "hi", "--model", "claude-opus-4-6", "--effort", "xhigh")
    assert code == 9 and "does not support effort" in err
    code, out, _ = run(capsys, "task", "list", "--json")
    assert json.loads(out) == []


def test_run_denial_approve_resume(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,
    tmp_path: Path,
) -> None:
    _use(monkeypatch, configured, "permission_denied.jsonl")
    code, out, _ = run(
        capsys, "run", "print 41+1 with python", "--model", "haiku", "--cwd", str(tmp_path)
    )
    assert code == 75, out
    assert "blocked, needs approval: Bash" in out
    assert "awaiting_approval" in out
    code, out, _ = run(capsys, "approvals", "list", "--json")
    approvals = json.loads(out)
    assert len(approvals) == 1
    task_id = approvals[0]["task_id"]
    assert run(capsys, "approvals", "approve", approvals[0]["id"])[0] == 0

    _use(monkeypatch, configured, "resume_approved.jsonl")
    code, out, _ = run(capsys, "task", "resume", task_id)
    assert code == 0, out
    assert "  > Bash: python3" in out
    assert "The command printed `42`." in out
    assert "completed" in out
    assert configured.calls()[1]["cwd"] == str(tmp_path)


def test_run_failure_exit_code(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, configured: FakeClaude
) -> None:
    _use(monkeypatch, configured, "invalid_model.jsonl", exit_code=1)
    code, out, _ = run(capsys, "run", "hi", "--model", "not-a-real-model-xyz", "--quiet")
    assert code == 1
    assert "failed" in out
    assert "issue with the selected model" in out


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process without a signal")
def test_a_command_ended_from_outside_stops_like_ctrl_c() -> None:
    code = (
        "import sys, time; from devflow.cli import main as m;"
        "wait = lambda a: (print('on', flush=True), time.sleep(30));"
        "p = m.build_parser; "
        "m.build_parser = lambda: (q := p(), q.set_defaults(handler=wait, command='x'))[0];"
        "sys.exit(m.main([]))"
    )
    with subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    ) as proc:
        assert proc.stdout is not None
        assert proc.stdout.readline() == "on\n"
        proc.terminate()
        _, said = proc.communicate(timeout=20)
    assert proc.returncode == 130
    assert "interrupted" in said
