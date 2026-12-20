"""Plan-first chat turns: interpret, ask blocking questions, take the answer (spec 5.2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.chat.service import ChatService, PreparedTurn, QueuedTurn
from devflow.config.settings import InterpretationSettings, RoutingRule
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import MessageRole, TaskState
from devflow.errors import InvalidTransitionError
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD, Env
from tests.integration.test_chat_service import _fixture as outcome_fixture
from tests.integration.test_interpreter import BRIEF
from tests.integration.test_interpreter import _fixture as brief_fixture

ASKING = {
    **BRIEF,
    "blocking_questions": ["Which dog breed?"],
    "inferred_assumptions": ["a generic dog shape"],
}


def _env(home: Path, fake: FakeClaude, tmp_path: Path, brief: object) -> Env:
    sequence = ",".join([brief_fixture(tmp_path, brief), outcome_fixture(tmp_path, GOOD)])
    return Env(home, fake, "", FAKE_CLAUDE_SEQUENCE=sequence)


def _plan(env: Env, conversation_id: str, text: str) -> PreparedTurn:
    turn = env.chat.submit(conversation_id, text, runtime="claude-cli", plan=True)
    assert isinstance(turn, PreparedTurn) and turn.plan
    return turn


def test_plan_without_questions_interprets_then_runs(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, BRIEF)
    conv = env.chat.create_conversation()
    turn = env.chat.execute(_plan(env, conv.id, "make a low-poly dog"))

    assert turn.task.state == TaskState.COMPLETED
    assert turn.interpretation is not None and turn.interpretation.brief is not None
    assert not turn.awaiting_input
    interpret_call, run_call = env.fake.calls()
    argv = interpret_call["argv"]
    assert argv[argv.index("--tools") + 1] == "Read,Glob,Grep"
    assert "blocking_questions" in argv[argv.index("--json-schema") + 1]
    assert "--tools" not in run_call["argv"]
    assert "Task brief" in str(run_call["stdin"])
    assert "triangle count under 2,000" in str(run_call["stdin"])

    messages = env.chat.messages(conv.id)
    assert [m.role for m in messages] == [
        MessageRole.USER,
        MessageRole.SYSTEM,
        MessageRole.ASSISTANT,
    ]
    assert messages[1].content.startswith("Plan: Make a low-poly dog")
    assert "Done when:" in messages[1].content
    assert messages[2].content == GOOD["response"]


def test_blocking_questions_pause_and_the_next_message_answers(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, ASKING)
    conv = env.chat.create_conversation()
    first = env.chat.execute(_plan(env, conv.id, "make a dog"))

    task_id = first.task.id
    assert first.awaiting_input and first.summary is None
    assert first.task.state == TaskState.PLANNING
    assert env.ctx.tasks.is_awaiting_input(task_id)
    assert "Which dog breed?" in first.assistant_message.content
    assert "a generic dog shape" in first.assistant_message.content
    assert len(env.fake.calls()) == 1  # nothing ran past the interpretation
    # Paused, not interrupted: a restart's recovery leaves it alone.
    assert env.ctx.tasks.recover_interrupted() == []
    assert env.chat.active_task(conv.id).id == task_id  # type: ignore[union-attr]

    answer = env.chat.submit(conv.id, "A corgi, please", runtime="claude-cli")
    assert isinstance(answer, PreparedTurn) and answer.answer and not answer.plan
    assert answer.task.id == task_id
    assert answer.task.brief is not None
    assert answer.task.brief.clarifications == ["A corgi, please"]
    assert not env.ctx.tasks.is_awaiting_input(task_id)

    done = env.chat.execute(answer)
    assert done.task.state == TaskState.COMPLETED
    run_stdin = str(env.fake.calls()[1]["stdin"])
    assert "Answers from the user" in run_stdin and "A corgi, please" in run_stdin

    rows = [(m.role.value, m.task_id, m.metadata.get("answer")) for m in env.chat.messages(conv.id)]
    assert rows == [
        ("user", task_id, None),
        ("assistant", task_id, None),
        ("user", task_id, True),
        ("assistant", task_id, None),
    ]
    with env.ctx.db.read() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE conversation_id = ?", (conv.id,)
        ).fetchone()[0]
    assert count == 1
    kinds = [e.kind for e in env.ctx.tasks.events(task_id)]
    assert kinds.index("task.awaiting_input") < kinds.index("task.input_received")


def test_answers_are_refused_unless_the_task_waits(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, BRIEF)
    conv = env.chat.create_conversation()
    turn = env.chat.execute(_plan(env, conv.id, "make a dog"))
    with pytest.raises(InvalidTransitionError, match="not waiting"):
        env.ctx.tasks.record_input(turn.task.id, "late answer")


def test_cancelling_a_waiting_task_frees_the_conversation(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, ASKING)
    conv = env.chat.create_conversation()
    first = env.chat.execute(_plan(env, conv.id, "make a dog"))
    env.ctx.tasks.cancel(first.task.id)
    assert env.chat.active_task(conv.id) is None

    nxt = env.chat.submit(conv.id, "something else", runtime="claude-cli")
    assert isinstance(nxt, PreparedTurn) and not nxt.answer
    assert nxt.task.id != first.task.id


def test_plan_flag_survives_the_queue(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> None:
    env = _env(home, fake_claude, tmp_path, BRIEF)
    conv = env.chat.create_conversation()
    first = env.chat.submit(conv.id, "first", runtime="claude-cli")
    queued = env.chat.submit(conv.id, "second", runtime="claude-cli", plan=True)
    assert isinstance(first, PreparedTurn) and isinstance(queued, QueuedTurn)
    assert queued.user_message.metadata["plan"] is True
    env.ctx.tasks.cancel(first.task.id)
    started = env.chat.start_queued(conv.id)
    assert started is not None and started.plan and started.task.id == queued.task.id


def test_unavailable_interpreter_runs_the_request_as_written(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, outcome_fixture(tmp_path, GOOD))
    chat = ChatService(
        env.ctx.db,
        env.ctx.tasks,
        env.runner,
        ContextBuilder(env.ctx.db, env.ctx.settings.context),
        InterpretationSettings(runtime="no-such-runtime"),
    )
    conv = chat.create_conversation()
    prepared = chat.submit(conv.id, "do it", runtime="claude-cli", plan=True)
    assert isinstance(prepared, PreparedTurn)
    turn = chat.execute(prepared)
    assert turn.task.state == TaskState.COMPLETED
    system = [m for m in chat.messages(conv.id) if m.role == MessageRole.SYSTEM]
    assert len(system) == 1 and system[0].content.startswith("Could not plan first")
    assert system[0].metadata["interpretation"] == "skipped"
    assert len(env.fake.calls()) == 1


def test_brief_events_are_redacted(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> None:
    secret = "sk-ant-api03-" + "x" * 40
    env = _env(home, fake_claude, tmp_path, {**ASKING, "blocking_questions": [f"use {secret}?"]})
    conv = env.chat.create_conversation()
    turn = env.chat.execute(_plan(env, conv.id, "make a dog"))
    assert secret not in turn.assistant_message.content
    assert secret not in json.dumps([e.payload for e in env.ctx.tasks.events(turn.task.id)])


def _flag(argv: object, name: str) -> str | None:
    assert isinstance(argv, list)
    return argv[argv.index(name) + 1] if name in argv else None


def test_routing_rules_pick_model_and_effort_from_the_brief(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, BRIEF)  # domain 3d_art, complexity medium
    env.runner.routing_rules = [
        RoutingRule(name="code", domains=["code"], model="opus"),
        RoutingRule(
            name="art", domains=["3d_art"], complexity=["medium"], model="sonnet", effort="high"
        ),
    ]
    conv = env.chat.create_conversation()
    turn = env.chat.execute(_plan(env, conv.id, "make a dog"))
    assert turn.task.state == TaskState.COMPLETED
    interpret_call, run_call = env.fake.calls()
    assert _flag(interpret_call["argv"], "--model") is None
    assert _flag(run_call["argv"], "--model") == "sonnet"
    assert _flag(run_call["argv"], "--effort") == "high"
    routed = [e.payload for e in env.ctx.tasks.events(turn.task.id) if e.kind == "task.routed"]
    assert routed == [
        {"rule": "art", "model": "sonnet", "effort": "high", "reasons": ["rule 'art' matched"]}
    ]
    assert turn.assistant_message.metadata["routing"]["rule"] == "art"


def test_routing_keeps_the_users_choice_and_skips_unsupported_options(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, BRIEF)
    env.runner.routing_rules = [
        RoutingRule(name="art", domains=["3d_art"], model="opus", effort="xhigh")
    ]
    conv = env.chat.create_conversation()
    # Opus 4.6 has no xhigh: the rule's effort cannot apply to the user's model.
    prepared = env.chat.submit(
        conv.id, "make a dog", runtime="claude-cli", model="claude-opus-4-6", plan=True
    )
    assert isinstance(prepared, PreparedTurn)
    turn = env.chat.execute(prepared)
    assert turn.task.state == TaskState.COMPLETED
    routed = next(e.payload for e in env.ctx.tasks.events(turn.task.id) if e.kind == "task.routed")
    assert (routed["model"], routed["effort"]) == ("claude-opus-4-6", None)
    assert any("kept your model claude-opus-4-6" in r for r in routed["reasons"])
    assert any(r.startswith("not applied:") for r in routed["reasons"])
    run_call = env.fake.calls()[1]
    assert _flag(run_call["argv"], "--model") == "claude-opus-4-6"
    assert _flag(run_call["argv"], "--effort") is None
