"""The runs of a workflow per version: outcomes, failing checks, fixes (EXP-004)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.domain.enums import TaskState
from devflow.orchestrator.workflow_history import budget_reports, summarize, workflow_runs
from tests.conftest import FakeClaude
from tests.integration.test_cli_runtimes import run
from tests.integration.test_web import client_factory  # noqa: F401
from tests.integration.test_workflow_runner import CHECK, FIX, RUN, Env, flow

MISSING = {
    "id": "lint",
    "type": "deterministic_validation",
    "depends_on": ["build"],
    "command": ["devflow-test-no-such-linter", "src"],
}


def _start(env: Env, writes: dict[str, dict[str, str]]) -> object:
    (env.workdir / "ok.txt").unlink(missing_ok=True)
    env.fake.record.unlink(missing_ok=True)  # FAKE_CLAUDE_WRITES counts calls per run
    env.use(FAKE_CLAUDE_WRITES=json.dumps(writes))
    return env.start()


@pytest.fixture
def history(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    env = Env(home, fake_claude, tmp_path)
    env.register(flow(RUN, CHECK, FIX))
    fixed = _start(env, {"2": {"ok.txt": "ok"}})  # fails first, the fix round fixes it
    assert fixed.task.state == TaskState.COMPLETED  # type: ignore[attr-defined]
    clean = _start(env, {"1": {"ok.txt": "ok"}})  # passes on its first run
    assert clean.task.state == TaskState.COMPLETED  # type: ignore[attr-defined]
    stuck = _start(env, {})  # the fix changes nothing: stops early
    assert stuck.task.state == TaskState.FAILED  # type: ignore[attr-defined]
    env.register(flow(RUN, CHECK, MISSING, FIX, version=2))
    v2 = _start(env, {"1": {"ok.txt": "ok"}})
    assert v2.task.state == TaskState.COMPLETED  # type: ignore[attr-defined]
    return env


def test_runs_and_patterns_per_version(history: Env) -> None:
    runs = workflow_runs(history.ctx.db, "test.flow")
    assert [r.version for r in runs] == [2, 1, 1, 1]  # newest first
    v2, stuck, clean, fixed = runs
    assert fixed.failed_first == ["has_ok"] and fixed.fixed == ["has_ok"]
    assert fixed.fix_cycles == 1
    assert clean.failed_first == [] and clean.fix_cycles == 0
    assert stuck.still_failing == ["has_ok"] and stuck.state == "failed" and stuck.error
    assert v2.unverified == ["lint"]

    newest, oldest = summarize(runs)
    assert newest.version == 2 and newest.unverified == {"lint": 1}
    assert oldest.line() == (
        "v1: 3 run(s), 2 completed, 1 failed; failed on first run: has_ok in 2 (fixed in 1); "
        "2 fix round(s) in all"
    )
    assert [r.task_id for r in workflow_runs(history.ctx.db, "test.flow", version=2)] == [
        v2.task_id
    ]
    assert workflow_runs(history.ctx.db, "other.flow") == []


def test_cli_and_api(
    history: Env,
    capsys: pytest.CaptureFixture[str],
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    code, out, _ = run(capsys, "workflow", "runs", "test.flow")
    assert code == 0
    assert "v2: 1 run(s), 1 completed, 0 failed; could not run: lint in 1" in out
    assert "v1: 3 run(s), 2 completed, 1 failed" in out
    assert "FAILED FIRST" in out and "has_ok" in out
    code, out, _ = run(capsys, "workflow", "runs", "test.flow", "--version", "1", "--json")
    data = json.loads(out)
    assert [v["version"] for v in data["versions"]] == [1] and len(data["runs"]) == 3
    code, out, _ = run(capsys, "workflow", "runs", "nothing.here")
    assert code == 0 and "no runs of nothing.here yet" in out

    client, _, _ = client_factory("")
    body = client.get("/api/workflows/test.flow/runs?version=2").json()
    assert body["versions"][0]["unverified"] == {"lint": 1} and len(body["runs"]) == 1


def test_planned_budgets_against_what_runs_used(
    history: Env, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = workflow_runs(history.ctx.db, "test.flow", version=1)
    assert sorted(r.runtime_calls for r in runs) == [1, 2, 2]  # build, plus one fix round
    assert all(r.active_seconds > 0 for r in runs)
    (report,) = budget_reports(history.ctx.db, "test.flow", runs)
    assert report.runs == 3 and report.planned["max_refinement_cycles"] == 3
    assert report.planned["max_runtime_calls"] is None
    assert (
        report.used_max["max_runtime_calls"] == 2 and report.used_mean["max_runtime_calls"] == 1.7
    )
    assert report.stopped_by == {}
    assert "runtime calls 1.7 on average, 2 at most (no limit set)" in report.line()
    assert "fix rounds 0.7 on average, 1 at most (planned at most 3)" in report.line()

    # A run stopped by a budget says so.
    history.register(flow(RUN, CHECK, FIX, version=3, budgets={"max_runtime_calls": 1}))
    stopped = _start(history, {"2": {"ok.txt": "ok"}})
    assert stopped.task.state == TaskState.FAILED  # type: ignore[attr-defined]
    (v3,) = workflow_runs(history.ctx.db, "test.flow", version=3)
    assert v3.budget_stop == "max_runtime_calls" and v3.runtime_calls == 1
    newest = budget_reports(history.ctx.db, "test.flow", [v3])[0]
    assert newest.stopped_by == {"max_runtime_calls": 1}
    assert "runtime calls 1 on average, 1 at most (planned at most 1)" in newest.line()

    code, out, _ = run(capsys, "workflow", "runs", "test.flow")
    assert code == 0 and "v3 budgets over 1 finished run(s):" in out and "CALLS" in out
