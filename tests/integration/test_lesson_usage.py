"""Which tasks each validated lesson reached in their context (CTX-009, in part)."""

from __future__ import annotations

import json

import pytest

from devflow.domain.enums import KnowledgeStatus, TaskState
from devflow.experience.usage import lesson_usage
from tests.integration.test_chat_service import Env, env  # noqa: F401
from tests.integration.test_cli_runtimes import run


def test_a_promoted_lesson_is_counted_in_the_tasks_it_reached(
    env: Env,  # noqa: F811
    capsys: pytest.CaptureFixture[str],
) -> None:
    conv = env.chat.create_conversation(project="obby")
    first = env.chat.send(conv.id, "Add a coin pickup", runtime="claude-cli")
    (candidate,) = env.experience.list_records(status=KnowledgeStatus.CANDIDATE)
    assert lesson_usage(env.ctx.db) == []  # nothing validated yet

    env.experience.promote(candidate.id)
    (before,) = lesson_usage(env.ctx.db)
    assert before.tasks == 0 and "not in any task's context yet" in before.line()

    second = env.chat.send(conv.id, "Make the coins spin", runtime="claude-cli")
    assert second.task.state == TaskState.COMPLETED
    (use,) = [u for u in lesson_usage(env.ctx.db) if u.record_id == candidate.id]
    assert use.tasks == 1 and use.task_ids == [second.task.id] and use.completed == 1
    assert first.task.id not in use.task_ids  # it was not validated yet then
    assert use.validation == {"passed": 1}
    project_id = second.task.project_id
    assert lesson_usage(env.ctx.db, project_id=project_id)[0].tasks == 1

    code, out, _ = run(capsys, "experience", "usage")
    assert code == 0 and "in the context of 1 task(s): 1 completed, 0 failed" in out
    assert "presence in a context, not proof that it helped" in out
    code, out, _ = run(capsys, "experience", "usage", "--json")
    assert json.loads(out)[0]["record_id"] == candidate.id
