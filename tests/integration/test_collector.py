"""Result collection from git, against real repositories.

A bare repository stands in for the GitHub remote, the project checkout is a clone
of it, and a second clone plays the cloud session that pushes the result branch.
Only the routine fire itself is answered by a local stand-in (as in test_runner).
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.config.settings import RoutineProfile
from devflow.domain.enums import SessionState, TaskState, ValidationStatus
from devflow.errors import GitError, InvalidTransitionError, ValidationError
from devflow.orchestrator.collector import (
    MAX_OUTCOME_BYTES,
    delivery_instructions,
    outcome_path,
    result_branch,
)
from devflow.orchestrator.runner import ExecutionRunner
from devflow.runtimes.claude_routine import MAX_TEXT_CHARS, ClaudeRoutineAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import sessions as sessions_repo
from devflow.vcs.git import GitRepo, RefNotFoundError


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "test@example.invalid")


def git(cwd: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=os.environ
    )
    return out.stdout.strip()


class Repos:
    def __init__(self, tmp_path: Path) -> None:
        self.remote = tmp_path / "remote.git"
        git(tmp_path, "init", "--bare", "-b", "main", str(self.remote))
        seed = tmp_path / "seed"
        git(tmp_path, "clone", str(self.remote), str(seed))
        (seed / "app.py").write_text("print('v1')\n")
        (seed / "old.txt").write_text("old\n")
        git(seed, "add", ".")
        git(seed, "commit", "-m", "initial")
        git(seed, "push", "origin", "main")
        self.project = tmp_path / "project"
        git(tmp_path, "clone", str(self.remote), str(self.project))
        self.worker = tmp_path / "worker"
        git(tmp_path, "clone", str(self.remote), str(self.worker))

    def push_result(
        self, task_id: str, *, outcome: dict[str, object] | str | None, extra: bool = True
    ) -> None:
        w = self.worker
        git(w, "checkout", "-b", result_branch(task_id), "origin/main")
        (w / "app.py").write_text("print('v2')\n")
        if extra:
            git(w, "mv", "old.txt", "renamed.txt")
            (w / "new.py").write_text("x = 1\n")
        git(w, "add", ".")
        git(w, "commit", "-m", "Update app output")
        if outcome is not None:
            path = w / outcome_path(task_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(outcome if isinstance(outcome, str) else json.dumps(outcome))
            git(w, "add", ".")
            git(w, "commit", "-m", "Add DevFlow outcome")
        git(w, "push", "origin", result_branch(task_id))


class _FireOK:
    def __init__(self, body: bytes) -> None:
        self.status = 200
        self.headers: dict[str, str] = {}
        self.body = body

    def __enter__(self) -> _FireOK:
        return self

    def __exit__(self, *a: object) -> None:
        pass

    def read(self) -> bytes:
        return self.body


def _setup(
    home: Path, repos: Repos, *, declared_model: str | None = "sonnet"
) -> tuple[AppContext, ExecutionRunner, list[str]]:
    body = json.dumps(
        {
            "type": "routine_fire",
            "claude_code_session_id": "session_01AB",
            "claude_code_session_url": "https://claude.ai/code/session_01AB",
        }
    ).encode()
    sent: list[str] = []

    def opener(request: object, timeout: float) -> _FireOK:
        sent.append(json.loads(request.data)["text"])  # type: ignore[attr-defined]
        return _FireOK(body)

    adapter = ClaudeRoutineAdapter(
        RoutineProfile(
            name="cloud",
            routine_id="trig_1",
            token_ref="env:T",
            declared_model=declared_model,
        ),
        secret_resolver=lambda ref: "sk-ant-oat01-" + "Z" * 30,
        opener=opener,
    )
    ctx, _, _ = initialize(home)
    runner = ExecutionRunner(
        ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([adapter]), ctx.experience.learner
    )
    with ctx.db.transaction() as conn:
        projects_repo.create(conn, name="demo", root_path=str(repos.project))
    return ctx, runner, sent


GOOD = {
    "response": "Changed the greeting to v2 and tidied the files.",
    "summary": "Updated app output.",
    "changed_files": ["app.py", "new.py"],
    "checks": [{"name": "python app.py", "status": "passed", "evidence": "printed v2"}],
    "lessons": [
        {"statement": "app.py output is checked by running it directly", "evidence": "printed v2"}
    ],
}


def test_dispatch_then_collect(home: Path, tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    ctx, runner, sent = _setup(home, repos)
    task = ctx.tasks.submit("update the greeting", project="demo")
    runner.run_task(task.id, runtime="routine:cloud", model="sonnet")

    text = sent[0]
    assert text.startswith(f"DevFlow task: {task.id}\n\n")
    assert result_branch(task.id) in text and outcome_path(task.id) in text
    assert len(text) < MAX_TEXT_CHARS

    assert runner.collect_result(task.id) is None
    assert ctx.tasks.get(task.id).state == TaskState.EXECUTING

    repos.push_result(task.id, outcome=GOOD)
    summary = runner.collect_result(task.id)
    assert summary is not None
    assert summary.task.state == TaskState.COMPLETED
    assert summary.session.state == SessionState.COMPLETED
    outcome = summary.outcome
    assert outcome is not None
    assert outcome.summary == "Updated app output."
    assert set(outcome.changed_files) == {"app.py", "new.py", "renamed.txt"}
    v = outcome.validation
    assert v.status == ValidationStatus.PARTIAL, v
    assert v.checks_passed[0].startswith(f"result branch {result_branch(task.id)} found")
    assert "outcome file matches the DevFlow schema" in v.checks_passed
    assert "runtime reported passed: python app.py" in v.unverified
    assert any(u.startswith("model sonnet (declared") for u in v.unverified)
    assert outcome.metrics["commit_count"] == 2
    assert outcome.metrics["base_branch"] == "main"
    assert summary.result.text == GOOD["response"]

    kinds = [e.kind for e in ctx.tasks.events(task.id)]
    for kind in ("result.collected", "task.response", "learning.done", "session.cleanup"):
        assert kind in kinds
    report = summary.session.cleanup_report or {}
    assert any(result_branch(task.id) in r for r in report["retained"])
    assert any("claude.ai" in r for r in report["user_action_required"])
    lessons = ctx.experience.list_records()
    assert [r.statement for r in lessons] == [GOOD["lessons"][0]["statement"]]  # type: ignore[index]

    with pytest.raises(InvalidTransitionError):
        runner.collect_result(task.id)


def test_outcome_file_claims_are_checked_against_git(home: Path, tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos, declared_model=None)
    task = ctx.tasks.submit("update", project="demo")
    runner.run_task(task.id, runtime="routine:cloud")
    claims = {**GOOD, "changed_files": ["app.py", "docs/missing.md"], "checks": []}
    repos.push_result(task.id, outcome=claims, extra=False)
    summary = runner.collect_result(task.id)
    assert summary is not None and summary.outcome is not None
    v = summary.outcome.validation
    assert v.status == ValidationStatus.FAILED
    assert v.checks_failed == ["outcome lists files the branch does not change: docs/missing.md"]
    assert summary.outcome.changed_files == ["app.py"]


def test_missing_and_invalid_outcome_files(home: Path, tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos, declared_model=None)

    first = ctx.tasks.submit("no outcome file", project="demo")
    runner.run_task(first.id, runtime="routine:cloud")
    repos.push_result(first.id, outcome=None, extra=False)
    summary = runner.collect_result(first.id)
    assert summary is not None and summary.outcome is not None
    assert summary.outcome.validation.status == ValidationStatus.PARTIAL
    assert summary.outcome.validation.unverified[0].startswith("no outcome file at")
    assert summary.outcome.summary == "Update app output"
    assert "Update app output" in (summary.result.text or "")

    git(repos.worker, "checkout", "main")
    second = ctx.tasks.submit("bad outcome file", project="demo")
    runner.run_task(second.id, runtime="routine:cloud")
    repos.push_result(second.id, outcome="{not json", extra=False)
    summary = runner.collect_result(second.id)
    assert summary is not None and summary.outcome is not None
    assert summary.outcome.validation.status == ValidationStatus.FAILED
    assert "not valid JSON" in summary.outcome.validation.checks_failed[0]


def test_secrets_in_outcome_are_redacted(home: Path, tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos)
    task = ctx.tasks.submit("update", project="demo")
    runner.run_task(task.id, runtime="routine:cloud")
    secret = "sk-ant-api03-" + "Q" * 40
    repos.push_result(task.id, outcome={**GOOD, "response": f"done, key {secret}"})
    summary = runner.collect_result(task.id)
    assert summary is not None
    events = json.dumps([e.payload for e in ctx.tasks.events(task.id)])
    assert secret not in events and secret not in (summary.result.text or "")


def test_chat_collect_adds_the_reply(home: Path, tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos)
    ctx.chat.runner = runner
    conversation = ctx.chat.create_conversation(project="demo")
    turn = ctx.chat.send(conversation.id, "update the greeting", runtime="routine:cloud")
    assert "cloud session" in turn.assistant_message.content
    assert ctx.chat.collect(turn.task.id) is None
    repos.push_result(turn.task.id, outcome=GOOD)
    collected = ctx.chat.collect(turn.task.id)
    assert collected is not None
    assert collected.assistant_message.content == GOOD["response"]
    assert collected.assistant_message.metadata["validation"] == "partial"
    assert ctx.chat.active_task(conversation.id) is None


def test_collect_errors(home: Path, tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos)
    plain = ctx.tasks.submit("not dispatched", project="demo")
    with pytest.raises(InvalidTransitionError):
        runner.collect_result(plain.id)

    task = ctx.tasks.submit("update", project="demo")
    runner.run_task(task.id, runtime="routine:cloud")
    with pytest.raises(ValidationError, match="no branch 'trunk'"):
        runner.collect_result(task.id, base_branch="trunk")
    with pytest.raises(ValidationError, match="invalid git remote"):
        runner.collect_result(task.id, remote="-oops")
    with pytest.raises(GitError):
        runner.collect_result(task.id, remote="nowhere")
    assert ctx.tasks.get(task.id).state == TaskState.EXECUTING


def test_cancel_detaches_the_cloud_session(home: Path, tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos)
    task = ctx.tasks.submit("update", project="demo")
    runner.run_task(task.id, runtime="routine:cloud")
    ctx.tasks.cancel(task.id)
    with ctx.db.read() as conn:
        (session,) = sessions_repo.list_for_task(conn, task.id)
    assert session.state == SessionState.CANCELLED
    detached = [e for e in ctx.tasks.events(task.id) if e.kind == "session.detached"]
    assert "may still be running" in detached[0].payload["note"]


def test_git_repo_primitives(tmp_path: Path) -> None:
    repos = Repos(tmp_path)
    with pytest.raises(GitError, match="not a git work tree"):
        GitRepo(tmp_path)
    repo = GitRepo(repos.project)
    assert repo.remote_default_branch("origin") == "main"
    with pytest.raises(RefNotFoundError):
        repo.fetch_branches("origin", ["claude/devflow-nothing"])
    with pytest.raises(ValidationError):
        repo.fetch_branches("origin", ["bad..name"])

    git(repos.worker, "checkout", "-b", "feature")
    (repos.worker / "big.bin").write_bytes(b"x" * (MAX_OUTCOME_BYTES + 1))
    git(repos.worker, "rm", "-q", "old.txt")
    git(repos.worker, "add", ".")
    git(repos.worker, "commit", "-m", "big")
    git(repos.worker, "push", "origin", "feature")
    refs = repo.fetch_branches("origin", ["feature", "main"])
    head = repo.resolve(refs["feature"])
    base = repo.resolve(refs["main"])
    assert head and base and repo.merge_base(base, head) == base
    changes = {c.path: c.status for c in repo.changed_files(base, head)}
    assert changes == {"big.bin": "A", "old.txt": "D"}
    assert repo.read_file(head, "absent.json", max_bytes=10) is None
    with pytest.raises(GitError, match="larger than"):
        repo.read_file(head, "big.bin", max_bytes=MAX_OUTCOME_BYTES)
    with pytest.raises(ValidationError):
        repo.read_file(head, "../etc/passwd", max_bytes=10)


def test_delivery_instructions_mention_branch_and_schema() -> None:
    text = delivery_instructions("task_01ABCDEFGHJKMNPQRSTVWXYZ01")
    assert "claude/devflow-task_01ABCDEFGHJKMNPQRSTVWXYZ01" in text
    assert ".devflow/outcomes/task_01ABCDEFGHJKMNPQRSTVWXYZ01.json" in text
    assert '"required":["response","summary"]' in text


def test_cli_collect(home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from devflow.cli.main import main

    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos)
    task = ctx.tasks.submit("update", project="demo")
    runner.run_task(task.id, runtime="routine:cloud")

    assert main(["task", "collect", task.id]) == 75
    assert f"no branch {result_branch(task.id)}" in capsys.readouterr().out
    repos.push_result(task.id, outcome=GOOD)
    assert main(["task", "collect", task.id]) == 0
    out = capsys.readouterr().out
    assert GOOD["response"] in out and "validation partial" in out
    assert ctx.tasks.get(task.id).state == TaskState.COMPLETED


def test_web_collect(home: Path, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from devflow.web.app import CLIENT_HEADER, create_app
    from devflow.web.runs import RunManager

    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos)
    ctx.runner = runner
    ctx.chat.runner = runner
    conversation = ctx.chat.create_conversation(project="demo")
    turn = ctx.chat.send(conversation.id, "update the greeting", runtime="routine:cloud")
    app = create_app(ctx, allowed_hosts={"testserver"}, runs=RunManager())
    headers = {CLIENT_HEADER: "test"}
    with TestClient(app) as client:
        url = f"/api/tasks/{turn.task.id}/collect"
        r = client.post(url, headers=headers)
        assert r.status_code == 200 and r.json()["status"] == "not_ready"
        r = client.post(url, json={"remote": "nowhere"}, headers=headers)
        assert r.status_code == 502
        repos.push_result(turn.task.id, outcome=GOOD)
        r = client.post(url, json={}, headers=headers)
        assert r.json() == {
            "task_id": turn.task.id,
            "status": "collected",
            "state": "completed",
            "validation": "partial",
        }
        messages = client.get(f"/api/conversations/{conversation.id}").json()["messages"]
        assert messages[-1]["content"] == GOOD["response"]
        assert client.post(url, headers=headers).status_code == 409


def test_collect_keeps_the_lease_alive(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    from devflow.orchestrator import runner as runner_module

    repos = Repos(tmp_path)
    ctx, runner, _ = _setup(home, repos)
    task = ctx.tasks.submit("update", project="demo")
    runner.run_task(task.id, runtime="routine:cloud")
    repos.push_result(task.id, outcome=GOOD)

    class SlowRepo(GitRepo):
        def remote_default_branch(self, remote: str) -> str:
            time.sleep(0.4)  # a slow network call
            return super().remote_default_branch(remote)

    renewals: list[str] = []
    original = ctx.tasks.renew_lease

    def spy(task_id: str, owner: str) -> bool:
        renewals.append(task_id)
        return original(task_id, owner)

    monkeypatch.setattr(runner_module, "LEASE_RENEW_SECONDS", 0.05)
    monkeypatch.setattr(ctx.tasks, "renew_lease", spy)
    summary = runner.collect_result(task.id, repo=SlowRepo(repos.project))
    assert summary is not None and summary.task.state == TaskState.COMPLETED
    assert renewals and set(renewals) == {task.id}
