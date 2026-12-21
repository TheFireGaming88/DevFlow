"""Retention of raw runtime output and attachment files (CONV-008)."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from devflow.chat.attachments import AttachmentService, prompt_section
from devflow.config.settings import RetentionSettings
from devflow.core.clock import utcnow
from devflow.domain.enums import TaskState
from devflow.storage.repositories import attachments as attachments_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.retention import PRUNED_EVENT, RAW_EVENT_KINDS, describe, prune
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD, Env, _fixture
from tests.integration.test_cli_runtimes import configured, run  # noqa: F401


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    e = Env(home, fake_claude, _fixture(tmp_path, GOOD))
    with e.ctx.db.transaction() as conn:
        projects_repo.create(conn, name="game", root_path=str(tmp_path))
    return e


def _kinds(env: Env, task_id: str) -> list[str]:
    return [e.kind for e in env.ctx.tasks.events(task_id)]


def _done_task(env: Env, text: str = "hello") -> str:
    conv = env.chat.create_conversation(project="game")
    turn = env.chat.send(conv.id, text, runtime="claude-cli")
    assert turn.task.state == TaskState.COMPLETED
    return turn.task.id


def _set_state(env: Env, task_id: str, state: TaskState) -> None:
    with env.ctx.db.transaction() as conn:
        conn.execute("UPDATE tasks SET state = ? WHERE id = ?", (state.value, task_id))


def test_nothing_is_removed_without_a_policy(env: Env) -> None:
    task = _done_task(env)
    report = prune(env.ctx.db, RetentionSettings(), now=utcnow() + timedelta(days=3650))

    assert not report.anything and "no retention policy set" in describe(report)
    assert any(k in RAW_EVENT_KINDS for k in _kinds(env, task))


def test_raw_runtime_output_of_finished_tasks_goes_after_the_policy_days(env: Env) -> None:
    task = _done_task(env)
    before = _kinds(env, task)
    raw = [k for k in before if k in RAW_EVENT_KINDS]
    assert raw  # the fixture has tool calls and their results
    policy = RetentionSettings(runtime_events_days=30)

    assert prune(env.ctx.db, policy, now=utcnow() + timedelta(days=29)).events == 0
    dry = prune(env.ctx.db, policy, dry_run=True, now=utcnow() + timedelta(days=31))
    assert (dry.events, dry.event_tasks) == (len(raw), 1) and _kinds(env, task) == before
    assert "would remove" in describe(dry)

    report = prune(env.ctx.db, policy, now=utcnow() + timedelta(days=31))
    assert report.events == len(raw)
    after = _kinds(env, task)
    assert after == [k for k in before if k not in RAW_EVENT_KINDS]
    assert "runtime.result" in after and "task.outcome_recorded" in after  # records stay
    assert env.ctx.tasks.outcome(task) is not None
    with env.ctx.db.read() as conn:
        row = conn.execute(
            "SELECT payload_json FROM events WHERE kind = ? AND task_id IS NULL", (PRUNED_EVENT,)
        ).fetchone()
    assert json.loads(row["payload_json"])["events"] == len(raw)


def test_failed_tasks_keep_theirs_longer_and_active_tasks_keep_everything(env: Env) -> None:
    done, failed, active = _done_task(env, "a"), _done_task(env, "b"), _done_task(env, "c")
    _set_state(env, failed, TaskState.FAILED)
    _set_state(env, active, TaskState.EXECUTING)
    policy = RetentionSettings(runtime_events_days=10, failed_task_recovery_days=14)

    prune(env.ctx.db, policy, now=utcnow() + timedelta(days=12))
    has_raw = {t: any(k in RAW_EVENT_KINDS for k in _kinds(env, t)) for t in (done, failed, active)}
    assert has_raw == {done: False, failed: True, active: True}
    prune(env.ctx.db, policy, now=utcnow() + timedelta(days=15))
    assert not any(k in RAW_EVENT_KINDS for k in _kinds(env, failed))
    assert any(k in RAW_EVENT_KINDS for k in _kinds(env, active))


def test_attachment_files_go_and_their_rows_say_so(env: Env) -> None:
    files = AttachmentService(env.ctx.db)
    conv = env.chat.create_conversation(project="game")
    sent = files.add_bytes(conv.id, "shot.png", b"\x89PNG data")
    env.chat.send(conv.id, "look", runtime="claude-cli", attachments=[sent.id])
    unsent = files.add_bytes(conv.id, "left.txt", b"never sent")
    waiting_conv = env.chat.create_conversation(project="game")
    queued = files.add_bytes(waiting_conv.id, "q.txt", b"queued")
    env.chat.submit(waiting_conv.id, "later", runtime="claude-cli", attachments=[queued.id])
    policy = RetentionSettings(attachments_days=7)

    report = prune(env.ctx.db, policy, now=utcnow() + timedelta(days=8))
    assert (report.attachments, report.attachment_bytes) == (2, len(b"\x89PNG data") + 10)
    for a in (sent, unsent):
        current = files.get(a.id)
        assert current.removed_at is not None and not files.path_of(current).exists()
    assert files.get(queued.id).removed_at is None  # its task has not run yet
    assert files.path_of(queued).exists()
    with env.ctx.db.read() as conn:
        bound = attachments_repo.for_task(conn, files.get(sent.id).task_id or "")
    text = prompt_section(bound, files.root)
    assert text is not None and "shot.png: removed by the retention policy on" in text
    assert prune(env.ctx.db, policy, now=utcnow() + timedelta(days=9)).attachments == 0


def test_cli_prune(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    home: Path,
) -> None:
    code, out, _ = run(capsys, "retention", "prune")
    assert code == 0 and "no retention policy set" in out
    config = home / "config.toml"
    text = config.read_text().replace(
        "failed_task_recovery_days = 14\n",
        "failed_task_recovery_days = 14\nruntime_events_days = 30\nattachments_days = 7\n",
    )
    config.write_text(text)
    code, out, _ = run(capsys, "retention", "prune", "--dry-run", "--json")
    assert code == 0
    data = json.loads(out)
    assert data["dry_run"] is True and data["events"] == 0 and data["attachments"] == 0
    assert data["policy"]["runtime_events_days"] == 30
