"""Chat turns that run a registered workflow (CLI and service level)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.chat.service import ChatService, PreparedTurn, QueuedTurn
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import MessageRole, TaskState
from devflow.errors import ValidationError
from tests.conftest import FakeClaude
from tests.integration.test_chat_plan import ASKING
from tests.integration.test_interpreter import _fixture as brief_fixture
from tests.integration.test_workflow_runner import CHECK, RUN, Env, flow


def _chat(env: Env) -> ChatService:
    return ChatService(
        env.ctx.db,
        env.ctx.tasks,
        env.runner,
        ContextBuilder(env.ctx.db, env.ctx.settings.context),
        workflows=env.workflows,
    )


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    e = Env(home, fake_claude, tmp_path, FAKE_CLAUDE_WRITES=json.dumps({"2": {"ok.txt": "x"}}))
    e.register(flow(RUN, CHECK))
    return e


def _send(chat: ChatService, conv: str, text: str, env: Env, **kw: object) -> PreparedTurn:
    turn = chat.submit(conv, text, runtime="claude-cli", cwd=env.workdir, **kw)  # type: ignore[arg-type]
    assert isinstance(turn, PreparedTurn)
    return turn


def test_workflow_turn_gets_the_conversation_context_and_a_step_reply(env: Env) -> None:
    chat = _chat(env)
    conv = chat.create_conversation()
    chat.execute(_send(chat, conv.id, "remember: the file is called ok.txt", env))
    turn = chat.execute(_send(chat, conv.id, "now create it", env, workflow="test.flow"))

    assert turn.task.state == TaskState.COMPLETED
    assert turn.workflow is not None and turn.summary is None
    reply = turn.assistant_message
    assert reply.role == MessageRole.ASSISTANT
    assert "Workflow test.flow v1:" in reply.content
    assert "- build completed" in reply.content
    assert "- has_ok completed: `" in reply.content and "` passed" in reply.content
    assert reply.content.startswith("Added the coin pickup script.")
    assert reply.metadata["workflow"] == "test.flow v1"
    assert [s["id"] for s in reply.metadata["steps"]] == ["build", "has_ok"]
    user = turn.user_message
    assert user is not None
    assert user.metadata["workflow"] == {"id": "test.flow", "version": 1, "inputs": {}}
    second_call = env.fake.calls()[1]
    assert "remember: the file is called ok.txt" in str(second_call["stdin"])
    assert "# Workflow test.flow v1, step build" in str(second_call["stdin"])


def test_a_workflow_that_cannot_run_is_refused_before_anything_is_written(env: Env) -> None:
    chat = _chat(env)
    conv = chat.create_conversation()
    with pytest.raises(ValidationError, match="unknown inputs: colour"):
        chat.submit(
            conv.id, "x", runtime="claude-cli", workflow="test.flow", inputs={"colour": "red"}
        )
    with pytest.raises(ValidationError, match="without a workflow"):
        chat.submit(conv.id, "x", runtime="claude-cli", inputs={"colour": "red"})
    assert chat.messages(conv.id) == []
    assert env.ctx.tasks.list_tasks() == []


def test_a_queued_workflow_turn_keeps_its_pinned_version(env: Env) -> None:
    chat = _chat(env)
    conv = chat.create_conversation()
    first = _send(chat, conv.id, "first", env)
    queued = chat.submit(conv.id, "second", runtime="claude-cli", workflow="test.flow")
    assert isinstance(queued, QueuedTurn)
    env.register(flow({**RUN, "prompt": "v2"}, CHECK, version=2))

    env.ctx.tasks.cancel(first.task.id)
    prepared = chat.start_queued(conv.id)
    assert prepared is not None
    assert prepared.workflow == {"id": "test.flow", "version": 1, "inputs": {}}


def test_gate_pauses_the_chat_turn_and_resume_replies_in_the_conversation(env: Env) -> None:
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "x"}}))
    gate = {"id": "go", "type": "human_approval", "prompt": "Run the build?"}
    env.register(flow(gate, {**RUN, "depends_on": ["go"]}, CHECK, id="gated.flow"))
    chat = _chat(env)
    conv = chat.create_conversation()
    paused = chat.execute(_send(chat, conv.id, "go", env, workflow="gated.flow"))

    assert paused.task.state == TaskState.AWAITING_APPROVAL
    assert "paused and needs your approval" in paused.assistant_message.content
    assert "Run the build?" in paused.assistant_message.content
    assert chat.active_task(conv.id) is not None  # the conversation stays held
    approval_id = paused.assistant_message.metadata["approvals"][0]
    env.ctx.approvals.decide(approval_id, approve=True, channel="web")

    done = chat.resume(paused.task.id)
    assert done.task.state == TaskState.COMPLETED
    assert done.workflow is not None
    assert [m.role for m in chat.messages(conv.id)] == [
        MessageRole.USER,
        MessageRole.ASSISTANT,
        MessageRole.ASSISTANT,
    ]
    assert "- build completed" in chat.messages(conv.id)[-1].content


def test_plan_questions_then_the_answer_runs_the_workflow(env: Env, tmp_path: Path) -> None:
    env.use(
        fixture="",
        FAKE_CLAUDE_SEQUENCE=",".join([brief_fixture(tmp_path, ASKING), env.good]),
        FAKE_CLAUDE_WRITES=json.dumps({"2": {"ok.txt": "x"}}),
    )
    chat = _chat(env)
    conv = chat.create_conversation()
    asked = chat.execute(_send(chat, conv.id, "make a dog", env, plan=True, workflow="test.flow"))
    assert asked.awaiting_input and asked.task.state == TaskState.PLANNING

    answer = _send(chat, conv.id, "A corgi", env)
    assert answer.answer and answer.workflow == {"id": "test.flow", "version": 1, "inputs": {}}
    done = chat.execute(answer)
    assert done.task.state == TaskState.COMPLETED and done.workflow is not None
    run_call = env.fake.calls()[1]
    assert "A corgi" in str(run_call["stdin"]) and "step build" in str(run_call["stdin"])
