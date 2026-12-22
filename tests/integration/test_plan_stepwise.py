"""Plans from briefs: step-by-step runs and plan review, in the chat, the CLI and the API."""

from __future__ import annotations

from pathlib import Path

import pytest

from devflow.chat.service import ChatService, PreparedTurn
from devflow.config.settings import PlanningSettings
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import MessageRole, TaskState
from devflow.errors import ValidationError
from devflow.orchestrator.planner import PLAN_EVENT, REVIEW_QUESTION, plan_id
from devflow.orchestrator.workflow_runner import WorkflowExecutor
from devflow.storage.repositories import workflows as workflows_repo
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD, Env
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_interpreter import BRIEF
from tests.integration.test_web import client_factory  # noqa: F401
from tests.integration.test_workflow_runner import structured

ONE_SUBTASK = {**BRIEF, "subtasks": [{"key": "s1", "title": "Do it all"}]}


def _sequence(tmp_path: Path, brief: object, runs: int) -> str:
    files = [structured(tmp_path, "structured_success.jsonl", "brief.jsonl", brief)]  # type: ignore[arg-type]
    files += [structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)] * runs
    return ",".join(files)


def _env(
    home: Path,
    fake: FakeClaude,
    tmp_path: Path,
    brief: object = BRIEF,
    runs: int = 3,
    planning: PlanningSettings | None = None,
    sequence: str | None = None,
) -> Env:
    env = Env(home, fake, "", FAKE_CLAUDE_SEQUENCE=sequence or _sequence(tmp_path, brief, runs))
    context = ContextBuilder(env.ctx.db, env.ctx.settings.context)
    workflows = WorkflowExecutor(env.ctx.db, env.ctx.tasks, env.runner, env.ctx.approvals, context)
    env.chat = ChatService(
        env.ctx.db,
        env.ctx.tasks,
        env.runner,
        context,
        workflows=workflows,
        planning=planning,
    )
    return env


def _send(env: Env, conv_id: str, text: str, **kw: object) -> PreparedTurn:
    turn = env.chat.submit(conv_id, text, runtime="claude-cli", **kw)  # type: ignore[arg-type]
    assert isinstance(turn, PreparedTurn)
    return turn


def test_stepwise_runs_one_step_per_subtask_in_one_session(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path)
    conv = env.chat.create_conversation()
    turn = env.chat.execute(_send(env, conv.id, "make a dog", plan=True, stepwise=True))

    assert turn.task.state == TaskState.COMPLETED
    assert turn.workflow is not None
    assert [s.id for s in turn.workflow.steps] == ["s_s1", "s_s2", "s_s3"]
    assert all(s.status == "completed" for s in turn.workflow.steps)
    # The user reads the answer, not DevFlow's own names for a plan that simply worked.
    assert "s_s1" not in turn.assistant_message.content
    assert "Workflow plan." not in turn.assistant_message.content
    _, first, second, third = env.fake.calls()
    assert "--resume" not in first["argv"]  # type: ignore[operator]
    assert "--resume" in second["argv"] and "--resume" in third["argv"]  # type: ignore[operator]
    assert "Task brief" in str(first["stdin"]) and "Subtask s1: Block out the body" in str(
        first["stdin"]
    )
    assert "Subtask s2: Add studs" in str(second["stdin"])
    assert "This is the last subtask" in str(third["stdin"])

    notes = [m.content for m in env.chat.messages(conv.id) if m.role == MessageRole.SYSTEM]
    assert any(n.startswith(f"Plan {plan_id(turn.task.id)} v1:") for n in notes)
    kinds = [e.kind for e in env.ctx.tasks.events(turn.task.id)]
    assert PLAN_EVENT in kinds and "workflow.started" in kinds
    with env.ctx.db.read() as conn:
        record = workflows_repo.get_version(conn, plan_id(turn.task.id), 1)
    assert record.provenance == {"source": "brief", "task_id": turn.task.id}


def test_review_waits_for_go_ahead_then_runs_the_plan_stepwise(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path)
    conv = env.chat.create_conversation()
    first = env.chat.execute(
        _send(env, conv.id, "make a dog", plan=True, stepwise=True, review=True)
    )
    assert first.awaiting_input and first.task.state == TaskState.PLANNING
    assert first.assistant_message.metadata["review"] is True
    content = first.assistant_message.content
    assert content.startswith("Plan: Make a low-poly dog")
    assert "Plan plan.task_" in content and content.endswith(REVIEW_QUESTION)
    assert len(env.fake.calls()) == 1

    answer = _send(env, conv.id, "go ahead")
    assert answer.answer and answer.task.id == first.task.id
    done = env.chat.execute(answer)
    assert done.task.state == TaskState.COMPLETED and done.workflow is not None
    assert len(env.fake.calls()) == 4


def test_review_alone_runs_one_call_after_the_go_ahead(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, runs=1)
    conv = env.chat.create_conversation()
    first = env.chat.execute(_send(env, conv.id, "make a dog", plan=True, review=True))
    assert first.awaiting_input and "Plan plan.task_" not in first.assistant_message.content
    done = env.chat.execute(_send(env, conv.id, "Go ahead!"))
    assert done.task.state == TaskState.COMPLETED and done.workflow is None
    assert len(env.fake.calls()) == 2


def test_one_subtask_runs_as_one_call_with_a_note(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, brief=ONE_SUBTASK, runs=1)
    conv = env.chat.create_conversation()
    turn = env.chat.execute(_send(env, conv.id, "make a dog", plan=True, stepwise=True))
    assert turn.task.state == TaskState.COMPLETED and turn.workflow is None
    notes = [m.content for m in env.chat.messages(conv.id) if m.role == MessageRole.SYSTEM]
    assert any(n.startswith("Not running step by step: the brief has fewer") for n in notes)
    assert len(env.fake.calls()) == 2


def test_defaults_come_from_planning_settings(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _env(home, fake_claude, tmp_path, planning=PlanningSettings(stepwise=True))
    conv = env.chat.create_conversation()
    turn = env.chat.execute(_send(env, conv.id, "make a dog", plan=True))
    assert turn.workflow is not None and len(turn.workflow.steps) == 3
    # Without "plan first" nothing is planned, whatever the defaults say.
    with pytest.raises(ValidationError, match="need plan first"):
        env.chat.submit(conv.id, "x", runtime="claude-cli", stepwise=True)


def test_stepwise_and_a_registered_workflow_are_exclusive(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    from devflow.domain.workflow import parse_workflow
    from tests.integration.test_workflow_runner import RUN, flow

    env = _env(home, fake_claude, tmp_path)
    with env.ctx.db.transaction() as conn:
        workflows_repo.register_version(conn, parse_workflow(flow(RUN)), provenance={})
    conv = env.chat.create_conversation()
    with pytest.raises(ValidationError, match="not both"):
        env.chat.submit(
            conv.id, "x", runtime="claude-cli", plan=True, stepwise=True, workflow="test.flow"
        )
    assert env.chat.messages(conv.id) == []


def test_cli_run_plan_stepwise_and_review(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    sequence = _sequence(tmp_path, BRIEF, 3)
    _use(monkeypatch, configured, sequence.split(",")[0], FAKE_CLAUDE_SEQUENCE=sequence)
    work = tmp_path / "work"
    work.mkdir()
    code, out, err = run(
        capsys, "run", "make a dog", "--plan", "--stepwise", "--review", "--cwd", str(work)
    )
    assert code == 75, out + err
    assert "Plan plan.task_" in out and REVIEW_QUESTION in out
    task_id = out.split("devflow task answer ")[1].split()[0]

    code, out, err = run(capsys, "task", "answer", task_id, "go ahead", "--cwd", str(work))
    assert code == 0, out + err
    assert f"--- workflow {plan_id(task_id)} v1 ---" in out
    assert "completed    s_s3" in out
    calls = configured.calls()
    assert len(calls) == 4
    # The brief is made in the folder the work runs in, not the process's folder.
    assert {c["cwd"] for c in calls} == {str(work.resolve())}

    code, out, _ = run(capsys, "workflow", "list")
    assert plan_id(task_id) not in out
    code, out, _ = run(capsys, "workflow", "list", "--all")
    assert plan_id(task_id) in out
    code, _, err = run(capsys, "run", "x", "--stepwise")
    assert code != 0 and "need --plan" in err


def test_api_message_with_stepwise(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    tmp_path: Path,
) -> None:
    from tests.integration.test_web import H, _wait_task

    client, runs, _ = client_factory("", FAKE_CLAUDE_SEQUENCE=_sequence(tmp_path, BRIEF, 3))
    planning = client.get("/api/status").json()["planning"]
    assert planning == {
        "stepwise": False,
        "review": False,
        "fix_cycles": 2,
        "max_revisions": 3,
        "escalate_model": None,
        "escalate_effort": None,
        "fix_scope": "task_files",
    }
    conv = client.post("/api/conversations", json={}, headers=H).json()
    url = f"/api/conversations/{conv['id']}/messages"
    bad = client.post(url, json={"text": "x", "stepwise": True}, headers=H)
    assert bad.status_code == 422 and "need plan first" in bad.json()["error"]
    r = client.post(url, json={"text": "make a dog", "plan": True, "stepwise": True}, headers=H)
    assert r.status_code == 202, r.json()
    task_id = r.json()["task"]["id"]
    info = _wait_task(client, runs, task_id)
    assert info["task"]["state"] == "completed"  # type: ignore[index]
    reply = client.get(f"/api/conversations/{conv['id']}").json()["messages"][-1]
    assert reply["metadata"]["workflow"] == f"{plan_id(task_id)} v1"
    listed = [w["id"] for w in client.get("/api/workflows").json()]
    assert plan_id(task_id) not in listed


def test_a_validated_workflow_of_the_brief_domain_is_named_with_the_plan(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    from devflow.domain.enums import KnowledgeStatus
    from devflow.domain.workflow import parse_workflow
    from devflow.orchestrator.planner import reusable_workflows

    env = _env(home, fake_claude, tmp_path, brief={**BRIEF, "domain": "Code"})
    step = {"id": "work", "type": "runtime_execution"}
    with env.ctx.db.transaction() as conn:
        for wf_id, domain, versions in (
            ("team.change", "code", (1, 2)),
            ("team.draft", "code", (1,)),  # never validated: not named
            ("team.art", "three_d_art", (1,)),  # another domain
        ):
            for v in versions:
                wf = parse_workflow({"id": wf_id, "version": v, "domain": domain, "steps": [step]})
                workflows_repo.register_version(conn, wf)
                if wf_id != "team.draft":
                    workflows_repo.set_status(conn, wf_id, v, KnowledgeStatus.VALIDATED)
    assert [(r.workflow_id, r.version) for r in reusable_workflows(env.ctx.db, "code ")] == [
        ("team.change", 2)
    ]
    assert reusable_workflows(env.ctx.db, None) == []

    conv = env.chat.create_conversation()
    turn = env.chat.execute(_send(env, conv.id, "change it", plan=True, stepwise=True))
    assert turn.task.state == TaskState.COMPLETED
    notes = [m.content for m in env.chat.messages(conv.id) if m.role == MessageRole.SYSTEM]
    assert any("validated workflow(s) for this domain: team.change v2" in n for n in notes)
    (plan,) = [e.payload for e in env.ctx.tasks.events(turn.task.id) if e.kind == PLAN_EVENT]
    assert plan["reusable"] == [{"workflow_id": "team.change", "version": 2}]
