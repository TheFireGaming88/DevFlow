"""The next version of a workflow proposed from its recorded runs (EXP-006)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from devflow.domain.enums import KnowledgeStatus, TaskState
from devflow.errors import NotFoundError
from devflow.orchestrator.workflow_history import compare
from devflow.orchestrator.workflow_proposals import CHANGE, NOTE, propose, register_proposal
from devflow.storage.repositories import workflows as workflows_repo
from tests.conftest import FakeClaude
from tests.integration.test_cli_runtimes import run
from tests.integration.test_web import client_factory  # noqa: F401
from tests.integration.test_workflow_runner import FIX, RUN, Env, flow

SAYS_WHY = [
    sys.executable,
    "-c",
    "import pathlib,sys; pathlib.Path('ok.txt').exists() or sys.exit('ok.txt is missing')",
]
CHECK = {
    "id": "has_ok",
    "type": "deterministic_validation",
    "depends_on": ["build"],
    "command": SAYS_WHY,
}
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


def _state(result: object) -> TaskState:
    return result.task.state  # type: ignore[attr-defined, no-any-return]


@pytest.fixture
def fails_first(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> tuple[Env, list[str]]:
    """v1 ran 3 times: has_ok failed first and was fixed twice, passed first once."""
    env = Env(home, fake_claude, tmp_path)
    env.register(flow(RUN, CHECK, FIX))
    ids = []
    for writes in ({"2": {"ok.txt": "ok"}}, {"2": {"ok.txt": "ok"}}, {"1": {"ok.txt": "ok"}}):
        result = _start(env, writes)
        assert _state(result) == TaskState.COMPLETED
        ids.append(result.task.id)  # type: ignore[attr-defined]
    return env, ids


def test_a_check_failing_first_in_most_runs_warns_the_step_before_it(
    fails_first: tuple[Env, list[str]],
) -> None:
    env, ids = fails_first
    result = propose(env.ctx.db, "test.flow")
    assert result.base_version == 1 and result.runs == 3 and result.notes == []
    (change,) = result.changes
    assert change.kind == CHANGE and change.step == "build" and change.check == "has_ok"
    assert set(change.evidence) == set(ids[:2])
    assert change.text == (
        "warn step build about `has_ok`: it failed on its first run in 2 of 3 runs, "
        "fixed by a fix round in 2"
    )
    assert result.definition is not None and result.definition["version"] == 2
    build = next(s for s in result.definition["steps"] if s["id"] == "build")
    assert build["prompt"].startswith("Create ok.txt.\n\nEarlier runs: in 2 of 3 runs of v1,")
    assert "most often with: ok.txt is missing" in build["prompt"]
    others = [s for s in result.definition["steps"] if s["id"] != "build"]
    with env.ctx.db.read() as conn:
        v1 = workflows_repo.get_version(conn, "test.flow", 1)
    assert others == [s for s in v1.definition["steps"] if s["id"] != "build"]

    record = register_proposal(env.ctx.db, result)
    assert record.version == 2 and record.status == KnowledgeStatus.CANDIDATE
    assert record.provenance["source"] == "proposal" and record.provenance["based_on"] == 1
    assert record.provenance["changes"][0]["evidence"] == change.evidence
    again = propose(env.ctx.db, "test.flow", version=1)
    assert again.definition is None and again.reason == "these changes are already registered as v2"
    fresh = propose(env.ctx.db, "test.flow")
    assert fresh.base_version == 2 and fresh.reason == (
        "0 finished run(s) of v2; a proposal needs at least 2"
    )

    # The next run uses v2, and the runtime is told about the check.
    assert _state(_start(env, {"1": {"ok.txt": "ok"}})) == TaskState.COMPLETED
    prompt = str(env.fake.calls()[0]["stdin"])
    assert "# Workflow test.flow v2, step build" in prompt
    assert "the check `has_ok`" in prompt and "ok.txt is missing" in prompt


def test_notes_need_a_person_and_change_nothing(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, tmp_path)
    env.register(flow(RUN, CHECK, MISSING, FIX))
    assert _state(_start(env, {})) == TaskState.FAILED  # the fix changes nothing
    one = propose(env.ctx.db, "test.flow")
    assert one.definition is None and one.reason == (
        "1 finished run(s) of v1; a proposal needs at least 2"
    )
    assert _state(_start(env, {})) == TaskState.FAILED
    result = propose(env.ctx.db, "test.flow")
    kinds = {(p.kind, p.check) for p in result.proposals}
    assert (NOTE, "lint") in kinds and (NOTE, "has_ok") in kinds
    assert (CHANGE, "has_ok") in kinds  # failed first in both: the build step is warned
    (stuck,) = [p for p in result.notes if p.check == "has_ok"]
    assert "still failing after the fix rounds in 2 of 2 runs" in stuck.text
    assert "max_refinement_cycles (now 3)" in stuck.text
    (missing,) = [p for p in result.notes if p.check == "lint"]
    assert "could not run in 2 of 2 runs (devflow-test-no-such-linter was not found)" in (
        missing.text
    )
    assert propose(env.ctx.db, "test.flow", min_runs=3).reason == (
        "2 finished run(s) of v1; a proposal needs at least 3"
    )
    with pytest.raises(NotFoundError):
        propose(env.ctx.db, "test.flow", version=7)
    with pytest.raises(NotFoundError):
        propose(env.ctx.db, "nothing.here")


def test_cli_and_api(
    fails_first: tuple[Env, list[str]],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    code, out, _ = run(capsys, "workflow", "propose", "test.flow")
    assert code == 0
    assert "test.flow v1: 3 finished run(s) read" in out
    assert "change  warn step build about `has_ok`" in out
    assert "write v2 with --output FILE, or store it with --register" in out

    target = tmp_path / "proposed.yaml"
    code, out, _ = run(capsys, "workflow", "propose", "test.flow", "--output", str(target))
    assert code == 0 and f"wrote v2 to {target}" in out
    text = target.read_text(encoding="utf-8")
    assert text.startswith("# Proposed by `devflow workflow propose` from test.flow v1")
    code, out, _ = run(capsys, "workflow", "validate", str(target))
    assert code == 0 and "valid: test.flow v2" in out

    client, _, _ = client_factory("")
    body = client.get("/api/workflows/test.flow/proposals").json()
    assert body["base_version"] == 1 and body["definition"]["version"] == 2
    assert client.get("/api/workflows/nothing.here/proposals").status_code == 404

    code, out, _ = run(capsys, "workflow", "propose", "test.flow", "--register", "--json")
    data = json.loads(out)
    assert code == 0 and data["registered"] == 2
    code, out, _ = run(capsys, "workflow", "propose", "test.flow", "--version", "1")
    assert "nothing to change: these changes are already registered as v2" in out


def test_compare_promote_and_reject_roll_back(
    fails_first: tuple[Env, list[str]],
    capsys: pytest.CaptureFixture[str],
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    env, _ = fails_first
    register_proposal(env.ctx.db, propose(env.ctx.db, "test.flow"))
    assert _state(_start(env, {"1": {"ok.txt": "ok"}})) == TaskState.COMPLETED
    early = compare(env.ctx.db, "test.flow")
    assert early.verdict == "not_enough_runs" and (early.new.version, early.old.version) == (2, 1)
    assert _state(_start(env, {"1": {"ok.txt": "ok"}})) == TaskState.COMPLETED

    result = compare(env.ctx.db, "test.flow")
    assert result.verdict == "better"
    texts = {f["measure"]: (f["change"], f["text"]) for f in result.findings}
    assert texts["completed"] == ("same", "runs completed: 100% in v1 -> 100% in v2")
    assert (
        texts["first_pass"][0] == "better" and "33% in v1 -> 100% in v2" in texts["first_pass"][1]
    )
    assert texts["fix_rounds_per_run"] == (
        "better",
        "fix rounds per run: 0.67 in v1 -> 0.00 in v2",
    )
    assert texts["check:has_ok"][0] == "better"

    code, out, _ = run(capsys, "workflow", "compare", "test.flow")
    assert code == 0 and "test.flow v2 (candidate, 2 finished run(s)) against v1" in out
    assert "verdict  better (recorded runs on different requests" in out
    code, out, _ = run(capsys, "workflow", "promote", "test.flow", "2", "--reason", "fewer fixes")
    assert code == 0 and "test.flow v2 is validated" in out and "note:" not in out
    client, _, _ = client_factory("")
    body = client.get("/api/workflows/test.flow/compare?against=1").json()
    assert body["verdict"] == "better" and body["new"]["status"] == "validated"

    # Rolling back: rejecting v2 makes v1 the version runs use.
    code, out, _ = run(capsys, "workflow", "reject", "test.flow", "2", "--reason", "slower")
    assert code == 0 and "runs of test.flow use v1 by default" in out
    with env.ctx.db.read() as conn:
        v2 = workflows_repo.get_version(conn, "test.flow", 2)
    assert v2.status == KnowledgeStatus.REJECTED
    assert [r["status"] for r in v2.provenance["reviews"]] == ["validated", "rejected"]
    assert v2.provenance["reviews"][1]["reason"] == "slower"
    assert _state(_start(env, {"1": {"ok.txt": "ok"}})) == TaskState.COMPLETED
    assert "# Workflow test.flow v1, step build" in str(env.fake.calls()[0]["stdin"])
    assert propose(env.ctx.db, "test.flow").base_version == 1

    code, out, _ = run(capsys, "workflow", "list", "--json")
    marked = {(w["version"], w["default"]) for w in json.loads(out)}
    assert marked == {(1, True), (2, False)}  # v2 is rejected: runs use v1
    code, out, _ = run(capsys, "workflow", "reject", "test.flow", "1", "--reason", "done")
    assert "every version of test.flow is rejected now; it cannot run" in out
    with pytest.raises(NotFoundError, match=r"every version of workflow test\.flow was rejected"):
        env.start()


def test_rollback_returns_to_the_newest_validated_version(
    home: Path, fake_claude: FakeClaude, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = Env(home, fake_claude, tmp_path)
    for version in (1, 2, 3, 4):
        env.register(flow(RUN, CHECK, FIX, version=version))
    code, _, err = run(capsys, "workflow", "rollback", "test.flow", "--reason", "x")
    assert code != 0 and "no validated version before v4; name one with --to" in err
    run(capsys, "workflow", "promote", "test.flow", "2")
    run(capsys, "workflow", "reject", "test.flow", "3", "--reason", "broken")
    code, out, _ = run(capsys, "workflow", "rollback", "test.flow", "--reason", "v4 is slower")
    assert code == 0
    assert "rejected test.flow v4" in out and "v3" not in out.split("runs of")[0]
    assert "runs of test.flow use v2 (validated) by default" in out
    with env.ctx.db.read() as conn:
        v4 = workflows_repo.get_version(conn, "test.flow", 4)
        assert workflows_repo.default_version(conn, "test.flow").version == 2
    assert v4.provenance["reviews"][-1]["reason"] == "rolled back to v2: v4 is slower"
    code, _, err = run(capsys, "workflow", "rollback", "test.flow", "--to", "3", "--reason", "x")
    assert code != 0 and "v3 was rejected; pick another version" in err
    code, out, _ = run(capsys, "workflow", "rollback", "test.flow", "--to", "1", "--reason", "y")
    assert "rejected test.flow v2" in out and "use v1 (candidate) by default" in out


def test_a_budget_that_stops_runs_becomes_a_note(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, tmp_path)
    env.register(flow(RUN, CHECK, FIX, budgets={"max_runtime_calls": 1}))
    for _ in range(2):  # the check fails first; the fix round has no call left
        assert _state(_start(env, {"2": {"ok.txt": "ok"}})) == TaskState.FAILED
    result = propose(env.ctx.db, "test.flow")
    (note,) = [p for p in result.notes if p.check == "budgets.max_runtime_calls"]
    assert note.text.startswith("budgets.max_runtime_calls (now 1) stopped 2 of 2 runs")
    assert len(note.evidence) == 2
