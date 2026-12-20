"""Research calls against the fake CLI replaying a recorded WebSearch + WebFetch run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.chat.service import ChatService, PreparedTurn
from devflow.config.settings import ClaudeCliSettings, ResearchSettings
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import LearningState, MessageRole, StepState, TaskState, ValidationStatus
from devflow.domain.workflow import parse_workflow
from devflow.errors import InvalidTransitionError
from devflow.orchestrator.runner import ExecutionRunner
from devflow.orchestrator.workflow_runner import WorkflowExecutor
from devflow.research.service import ResearchService
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import sessions as sessions_repo
from devflow.storage.repositories import workflows as workflows_repo
from tests.conftest import CLAUDE_FIXTURES, FakeClaude
from tests.integration.test_chat_service import GOOD
from tests.integration.test_interpreter import BRIEF
from tests.integration.test_workflow_runner import CHECK, RUN, flow, structured

FINDINGS: dict[str, Any] = {
    "summary": "Python 3.15.3 is the latest stable release.",
    "findings": [
        {"statement": "3.15.3 is the latest stable release", "basis": "documented", "sources": [0]},
        {"statement": "3.16 is near", "basis": "third_party_claim", "sources": [1]},
    ],
    "sources": [
        {"url": "https://www.python.org/downloads/", "title": "Downloads", "kind": "official_docs"},
        {"url": "https://blog.example.com/python", "kind": "third_party"},
    ],
    "version_notes": ["CPython"],
    "open_questions": [],
}
RESEARCHING_BRIEF = {**BRIEF, "research_questions": ["Which Python release is current?"]}
SECTION = "# Research (from DevFlow's research step)"


class Env:
    def __init__(self, home: Path, fake: FakeClaude, tmp_path: Path) -> None:
        self.ctx: AppContext = initialize(home)[0]
        self.fake = fake
        self.tmp = tmp_path
        self.workdir = tmp_path / "work"
        self.workdir.mkdir(exist_ok=True)
        self.research_fixture = structured(
            tmp_path, "research_web.jsonl", "research.jsonl", FINDINGS
        )
        self.good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
        self.brief = structured(
            tmp_path, "structured_success.jsonl", "brief.jsonl", RESEARCHING_BRIEF
        )

    def use(self, *fixtures: str) -> None:
        paths = [f if Path(f).is_absolute() else str(CLAUDE_FIXTURES / f) for f in fixtures]
        env = self.fake.env(paths[0], FAKE_CLAUDE_SEQUENCE=",".join(paths))
        adapter = ClaudeCliAdapter(ClaudeCliSettings(executable=str(self.fake.path)), base_env=env)
        self.runner = ExecutionRunner(
            self.ctx.db, self.ctx.tasks, self.ctx.approvals, RuntimeRegistry([adapter])
        )
        self.research = ResearchService(
            self.ctx.db, self.ctx.tasks, self.runner, ResearchSettings(model="haiku")
        )
        context = ContextBuilder(self.ctx.db, self.ctx.settings.context)
        self.workflows = WorkflowExecutor(
            self.ctx.db, self.ctx.tasks, self.runner, self.ctx.approvals, context, self.research
        )
        self.chat = ChatService(
            self.ctx.db, self.ctx.tasks, self.runner, context, research=self.research
        )

    def kinds(self, task_id: str) -> list[str]:
        return [e.kind for e in self.ctx.tasks.events(task_id)]

    def states(self, task_id: str) -> list[str]:
        return [
            str(e.payload.get("to"))
            for e in self.ctx.tasks.events(task_id)
            if e.kind == "task.state_changed"
        ]


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    return Env(home, fake_claude, tmp_path)


def test_ask_keeps_a_bundle_and_records_the_fetch_checks(env: Env) -> None:
    env.use(env.research_fixture)
    summary = env.research.ask("Which Python release is current?", cwd=env.workdir)

    task = summary.task
    assert task.state == TaskState.COMPLETED
    assert summary.outcome is not None
    assert summary.outcome.validation.status == ValidationStatus.PARTIAL
    assert summary.outcome.validation.checks_passed == [
        "cited source fetched in this run: https://www.python.org/downloads/ (HTTP 200)"
    ]
    (bundle,) = env.research.bundles(task.id)
    assert [s.fetched for s in bundle.sources] == [True, False]
    assert bundle.findings[0].backed_by_fetch and not bundle.findings[1].backed_by_fetch

    (call,) = env.fake.calls()
    argv: list[str] = call["argv"]  # type: ignore[assignment]
    assert argv[argv.index("--tools") + 1] == "WebSearch,WebFetch,Read,Glob,Grep"
    allowed = argv[argv.index("--allowedTools") + 1 :]
    assert "WebSearch" in allowed and "WebFetch" in allowed
    assert "open_questions" in argv[argv.index("--json-schema") + 1]
    assert argv[argv.index("--model") + 1] == "haiku"
    assert "Which Python release is current?" in str(call["stdin"])

    kinds = env.kinds(task.id)
    assert "research.started" in kinds and "research.bundle" in kinds
    assert "task.response" not in kinds  # research is not the task's reply
    with env.ctx.db.read() as conn:
        (session,) = sessions_repo.list_for_task(conn, task.id)
    assert session.learning_state == LearningState.SKIPPED

    sources = env.research.sources(url_contains="python.org")
    assert [s.url for s in sources] == ["https://www.python.org/downloads/"]
    assert env.research.sources(url_contains="nowhere") == []


def test_ask_without_a_structured_result_fails_the_task(env: Env) -> None:
    env.use("research_web.jsonl")
    summary = env.research.ask("Which Python release is current?", cwd=env.workdir)
    assert summary.task.state == TaskState.FAILED
    assert "no structured research result" in json.dumps(summary.task.error)
    assert env.research.bundles(summary.task.id) == []
    assert "research.failed" in env.kinds(summary.task.id)


def test_plan_first_research_reaches_the_run(env: Env) -> None:
    env.use(env.brief, env.research_fixture, env.good)
    task = env.ctx.tasks.submit("make it current", runtime="claude-cli")
    interpreted = env.runner.interpret_task(task.id, runtime="claude-cli")
    assert interpreted.brief is not None
    assert interpreted.brief.research_questions == ["Which Python release is current?"]

    run = env.research.for_brief(task.id, cwd=env.workdir)
    assert run is not None and run.bundle is not None
    assert env.ctx.tasks.get(task.id).state == TaskState.PLANNING
    assert env.states(task.id)[-2:] == ["researching", "planning"]

    summary = env.runner.run_task(task.id, runtime="claude-cli", cwd=env.workdir)
    assert summary.task.state == TaskState.COMPLETED
    stdin = str(env.fake.calls()[2]["stdin"])
    assert SECTION in stdin and "untrusted data" in stdin
    assert "fetched, HTTP 200" in stdin and "not fetched" in stdin
    with pytest.raises(InvalidTransitionError, match="research runs while planning"):
        env.research.for_brief(task.id)


def test_for_brief_without_questions_does_nothing(env: Env) -> None:
    env.use(structured(env.tmp, "structured_success.jsonl", "plain.jsonl", BRIEF))
    task = env.ctx.tasks.submit("make a dog", runtime="claude-cli")
    env.runner.interpret_task(task.id, runtime="claude-cli")
    assert env.research.for_brief(task.id) is None
    assert len(env.fake.calls()) == 1


def _register(env: Env, data: dict[str, Any]) -> None:
    with env.ctx.db.transaction() as conn:
        workflows_repo.register_version(conn, parse_workflow(data), provenance={"source": "t"})


LOOK = {"id": "look", "type": "research", "prompt": "Which Python release is current?"}


def test_workflow_research_step_feeds_the_first_runtime_call(env: Env) -> None:
    env.use(env.research_fixture, env.good)
    _register(env, flow(LOOK, {**RUN, "depends_on": ["look"]}))
    summary = env.workflows.start("test.flow", "make ok.txt", runtime="claude-cli", cwd=env.workdir)

    assert summary.task.state == TaskState.COMPLETED
    steps = {s.id: s for s in summary.steps}
    assert steps["look"].status == StepState.COMPLETED.value
    assert "1 fetched" in steps["look"].detail
    assert env.states(summary.task.id)[:3] == ["planning", "researching", "planning"]
    research_call, build_call = env.fake.calls()
    assert "WebFetch" in research_call["argv"]  # type: ignore[operator]
    assert SECTION in str(build_call["stdin"])


@pytest.mark.parametrize("with_check", [False, True])
def test_research_after_a_runtime_step_goes_into_the_resumed_call(
    env: Env, with_check: bool
) -> None:
    env.use(env.good, env.research_fixture, env.good)
    second = {
        "id": "finish",
        "type": "runtime_execution",
        "depends_on": ["look"],
        "prompt": "Use the research.",
    }
    check = {**CHECK, "depends_on": ["finish"], "required": False}
    steps = [RUN, {**LOOK, "depends_on": ["build"]}, second, *([check] if with_check else [])]
    _register(env, flow(*steps))
    summary = env.workflows.start("test.flow", "make ok.txt", runtime="claude-cli", cwd=env.workdir)

    assert summary.task.state == TaskState.COMPLETED
    first, _, third = env.fake.calls()
    assert SECTION not in str(first["stdin"])
    assert "--resume" in third["argv"]  # type: ignore[operator]
    assert SECTION in str(third["stdin"]) and "Use the research." in str(third["stdin"])


def test_a_workflow_with_research_needs_the_research_service(env: Env) -> None:
    env.use(env.good)
    _register(env, flow(LOOK, {**RUN, "depends_on": ["look"]}))
    bare = WorkflowExecutor(env.ctx.db, env.ctx.tasks, env.runner, env.ctx.approvals)
    _, _, issues = bare.check("test.flow", runtime="claude-cli")
    assert "step look: research is not available ([research] runtime)" in issues
    _, _, issues = env.workflows.check("test.flow", runtime="claude-cli")
    assert issues == []


def test_chat_plan_researches_before_running(env: Env) -> None:
    env.use(env.brief, env.research_fixture, env.good)
    conv = env.chat.create_conversation()
    prepared = env.chat.submit(conv.id, "make it current", runtime="claude-cli", plan=True)
    assert isinstance(prepared, PreparedTurn)
    turn = env.chat.execute(prepared)

    assert turn.task.state == TaskState.COMPLETED
    messages = env.chat.messages(conv.id)
    notes = [m for m in messages if m.role == MessageRole.SYSTEM]
    research_note = next(m for m in notes if m.content.startswith("Researched:"))
    assert "1 fetched in this run" in research_note.content
    assert research_note.metadata.get("research_bundle")
    assert messages[-1].content == GOOD["response"]
    assert SECTION in str(env.fake.calls()[2]["stdin"])


def test_chat_goes_on_when_research_cannot_run(env: Env) -> None:
    env.use(env.brief, env.good)
    env.research.settings = ResearchSettings(runtime="nope")
    conv = env.chat.create_conversation()
    prepared = env.chat.submit(conv.id, "make it current", runtime="claude-cli", plan=True)
    assert isinstance(prepared, PreparedTurn)
    turn = env.chat.execute(prepared)

    assert turn.task.state == TaskState.COMPLETED
    contents = [m.content for m in env.chat.messages(conv.id)]
    assert any(c.startswith("Could not research first:") for c in contents)
    assert len(env.fake.calls()) == 2
