"""Unified Chat end to end with the fake Claude CLI (spec 16.1A acceptance items)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.app_context import initialize
from devflow.chat.service import ChatService
from devflow.config.settings import ClaudeCliSettings
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import (
    CleanupState,
    KnowledgeStatus,
    LearningState,
    MessageRole,
    StepState,
    TaskState,
)
from devflow.errors import UnsupportedOptionError, ValidationError
from devflow.experience.service import ExperienceService
from devflow.orchestrator.runner import ExecutionRunner
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import sessions as sessions_repo
from devflow.storage.repositories import tasks as tasks_repo
from tests.conftest import CLAUDE_FIXTURES, FakeClaude

GOOD = {
    "response": "Added the coin pickup script.",
    "summary": "Created CoinPickup.server.luau.",
    "changed_files": ["src/CoinPickup.server.luau"],
    "decisions": ["coins respawn after 10 seconds"],
    "open_issues": ["no sound yet"],
    "checks": [],
    "lessons": [
        {
            "statement": "Coin parts must be anchored or they fall through the map",
            "evidence": "unanchored coins fell in the first test",
        },
        {"statement": "ok", "evidence": "x"},
    ],
}


def _fixture(tmp_path: Path, structured: dict[str, object]) -> str:
    lines = (CLAUDE_FIXTURES / "structured_success.jsonl").read_text().splitlines()
    result = json.loads(lines[-1])
    result["structured_output"] = structured
    path = tmp_path / "chat_outcome.jsonl"
    path.write_text("\n".join([*lines[:-1], json.dumps(result)]) + "\n")
    return str(path)


class Env:
    def __init__(self, home: Path, fake: FakeClaude, fixture: str, **kw: str) -> None:
        self.ctx, _, _ = initialize(home)
        self.fake = fake
        self.experience = ExperienceService(self.ctx.db)
        self.use(fixture, **kw)

    def use(self, fixture: str, **kw: str) -> None:
        adapter = ClaudeCliAdapter(
            ClaudeCliSettings(executable=str(self.fake.path)),
            base_env=self.fake.env(fixture, **kw),  # type: ignore[arg-type]
        )
        self.runner = ExecutionRunner(
            self.ctx.db,
            self.ctx.tasks,
            self.ctx.approvals,
            RuntimeRegistry([adapter]),
            learner=self.experience.learner,
        )
        self.chat = ChatService(
            self.ctx.db,
            self.ctx.tasks,
            self.runner,
            ContextBuilder(self.ctx.db, self.ctx.settings.context),
        )


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    e = Env(home, fake_claude, _fixture(tmp_path, GOOD))
    from devflow.storage.repositories import projects as projects_repo

    with e.ctx.db.transaction() as conn:
        project = projects_repo.create(conn, name="obby", root_path=str(tmp_path))
        projects_repo.update_instructions(conn, project.id, "Use Luau strict mode.")
    return e


def test_send_runs_task_learns_and_keeps_history(env: Env, tmp_path: Path) -> None:
    conv = env.chat.create_conversation(project="obby")
    turn = env.chat.send(conv.id, "Add a coin pickup", runtime="claude-cli", model="haiku")
    assert turn.task.state == TaskState.COMPLETED
    assert turn.assistant_message.role == MessageRole.ASSISTANT
    assert turn.assistant_message.content == "Added the coin pickup script."
    meta = turn.assistant_message.metadata
    assert meta["effective_models"] == ["claude-haiku-5-5"] and meta["validation"] == "passed"
    assert env.chat.get_conversation(conv.id).title == "Add a coin pickup"

    # The project path is the working directory and the context carries instructions.
    first_call = env.fake.calls()[0]
    assert first_call["cwd"] == str(tmp_path)
    assert "Use Luau strict mode." in str(first_call["stdin"])
    assert str(first_call["stdin"]).rstrip().endswith("Add a coin pickup")

    # Selective learning ran before cleanup and produced one candidate.
    candidates = env.experience.list_records(status=KnowledgeStatus.CANDIDATE)
    assert [c.statement for c in candidates] == [
        "Coin parts must be anchored or they fall through the map"
    ]
    with env.ctx.db.read() as conn:
        session = sessions_repo.list_for_task(conn, turn.task.id)[0]
        step = tasks_repo.get_step(conn, turn.task.id, "context")
    assert session.learning_state == LearningState.DONE
    assert session.cleanup_state == CleanupState.DONE
    assert step is not None and step.state == StepState.COMPLETED
    kinds = [e.kind for e in env.ctx.tasks.events(turn.task.id)]
    assert kinds.index("learning.done") < kinds.index("session.cleanup")

    # The conversation outlives the cleaned-up execution session (16.1A).
    roles = [m.role for m in env.chat.messages(conv.id)]
    assert roles == [MessageRole.USER, MessageRole.ASSISTANT]

    # A follow-up carries the earlier exchange; a promoted lesson reaches context.
    env.experience.promote(candidates[0].id)
    env.chat.send(conv.id, "Make the coins spin", runtime="claude-cli")
    second = str(env.fake.calls()[1]["stdin"])
    assert "Add a coin pickup" in second and "Added the coin pickup script." in second
    assert "Coin parts must be anchored" in second
    assert len(env.chat.search("coin", conversation_id=conv.id)) >= 3


def test_unsupported_options_write_nothing(env: Env) -> None:
    conv = env.chat.create_conversation(project="obby")
    with pytest.raises(UnsupportedOptionError):
        env.chat.send(conv.id, "hi", runtime="claude-cli", model="claude-opus-4-6", effort="xhigh")
    assert env.chat.messages(conv.id) == []
    assert env.ctx.tasks.list_tasks() == []


def test_one_active_task_per_conversation(env: Env) -> None:
    conv = env.chat.create_conversation(project="obby")
    prepared = env.chat.prepare(conv.id, "first", runtime="claude-cli")
    with pytest.raises(ValidationError, match="still received"):
        env.chat.prepare(conv.id, "second", runtime="claude-cli")
    env.chat.execute(prepared)
    assert env.chat.prepare(conv.id, "second", runtime="claude-cli").task.id


def test_approval_flow_in_chat(env: Env) -> None:
    env.use("permission_denied.jsonl")
    conv = env.chat.create_conversation(project="obby")
    turn = env.chat.send(conv.id, "print 41+1 with python", runtime="claude-cli")
    assert turn.task.state == TaskState.AWAITING_APPROVAL
    approval_id = turn.assistant_message.metadata["approvals"][0]
    assert "need your approval" in turn.assistant_message.content
    assert approval_id in turn.assistant_message.content
    env.ctx.approvals.decide(approval_id, approve=True, channel="web")
    env.use("resume_approved.jsonl")
    resumed = env.chat.resume(turn.task.id)
    assert resumed.task.state == TaskState.COMPLETED
    assert resumed.assistant_message.content == "The command printed `42`."
    assert len(env.chat.messages(conv.id)) == 3


def test_unavailable_runtime_becomes_system_message(env: Env) -> None:
    env.use("structured_success.jsonl", FAKE_CLAUDE_LOGGED_IN="0")
    conv = env.chat.create_conversation()
    turn = env.chat.send(conv.id, "hello", runtime="claude-cli")
    assert turn.task.state == TaskState.FAILED
    assert turn.assistant_message.role == MessageRole.SYSTEM
    assert "not signed in" in turn.assistant_message.content
