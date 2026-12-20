"""Plan review answers: approve, or revise the plan with the changes asked for (M7e)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from devflow.config.settings import PlanningSettings
from devflow.domain.enums import TaskState
from devflow.orchestrator.interpreter import REVISED_EVENT
from devflow.orchestrator.planner import REVIEW_QUESTION
from devflow.orchestrator.review import APPROVED_EVENT
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD, Env
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_interpreter import BRIEF
from tests.integration.test_plan_stepwise import _env, _send
from tests.integration.test_web import client_factory  # noqa: F401
from tests.integration.test_workflow_runner import structured

CORGI = {
    **BRIEF,
    "summary": "Make a low-poly corgi in meshed studs style.",
    "explicit_requirements": ["low-poly dog", "meshed studs style", "a corgi shape"],
}
ASKING = {**BRIEF, "blocking_questions": ["Which breed?"]}


def _review_env(
    home: Path, fake: FakeClaude, tmp_path: Path, steps: list[dict[str, Any]], **kw: Any
) -> Env:
    files = [
        structured(tmp_path, "structured_success.jsonl", f"step{i}.jsonl", data)
        for i, data in enumerate(steps)
    ]
    return _env(home, fake, tmp_path, sequence=",".join(files), **kw)


def test_changes_revise_the_plan_and_go_ahead_runs_the_revision(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _review_env(home, fake_claude, tmp_path, [BRIEF, CORGI, GOOD])
    conv = env.chat.create_conversation()
    first = env.chat.execute(_send(env, conv.id, "make a dog", plan=True, review=True))
    assert first.awaiting_input

    revised = env.chat.execute(_send(env, conv.id, "use a corgi shape"))
    assert revised.awaiting_input and revised.task.state == TaskState.PLANNING
    content = revised.assistant_message.content
    assert content.startswith("Revised the plan with your changes.")
    assert "Plan: Make a low-poly corgi" in content and content.endswith(REVIEW_QUESTION)
    calls = env.fake.calls()
    assert len(calls) == 2
    prompt = str(calls[1]["stdin"])
    assert "# The brief the user reviewed" in prompt and "Make a low-poly dog" in prompt
    assert "# Changes the user asked for\n\nuse a corgi shape" in prompt
    assert "--json-schema" in calls[1]["argv"]  # type: ignore[operator]
    task = env.ctx.tasks.get(first.task.id)
    assert task.brief is not None and task.brief.summary.startswith("Make a low-poly corgi")
    assert task.brief.clarifications == ["use a corgi shape"]  # kept for the run
    revisions = [e for e in env.ctx.tasks.events(task.id) if e.kind == REVISED_EVENT]
    assert [e.payload["revised"] for e in revisions] == [True]

    done = env.chat.execute(_send(env, conv.id, "go ahead"))
    assert done.task.state == TaskState.COMPLETED
    run_prompt = str(env.fake.calls()[2]["stdin"])
    assert "Make a low-poly corgi" in run_prompt and "use a corgi shape" in run_prompt
    assert env.ctx.tasks.has_event(task.id, APPROVED_EVENT)


def test_revisions_stop_at_the_limit_without_a_runtime_call(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _review_env(
        home,
        fake_claude,
        tmp_path,
        [BRIEF, CORGI, GOOD],
        planning=PlanningSettings(max_revisions=1),
    )
    conv = env.chat.create_conversation()
    env.chat.execute(_send(env, conv.id, "make a dog", plan=True, review=True))
    env.chat.execute(_send(env, conv.id, "use a corgi shape"))
    limited = env.chat.execute(_send(env, conv.id, "and make it blue"))
    assert limited.awaiting_input and "revised 1 times, the limit" in (
        limited.assistant_message.content
    )
    assert len(env.fake.calls()) == 2
    done = env.chat.execute(_send(env, conv.id, "ok"))
    assert done.task.state == TaskState.COMPLETED
    assert len(env.fake.calls()) == 3


def test_an_unusable_revision_keeps_the_plan_under_review(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _review_env(home, fake_claude, tmp_path, [BRIEF, {"nonsense": True}, GOOD])
    conv = env.chat.create_conversation()
    first = env.chat.execute(_send(env, conv.id, "make a dog", plan=True, review=True))
    kept = env.chat.execute(_send(env, conv.id, "use a corgi shape"))
    assert kept.awaiting_input
    content = kept.assistant_message.content
    assert content.startswith("Could not revise the plan (") and "It is unchanged." in content
    assert "Plan: Make a low-poly dog" in content
    task = env.ctx.tasks.get(first.task.id)
    assert task.state == TaskState.PLANNING and task.brief is not None
    assert task.brief.summary.startswith("Make a low-poly dog")
    revisions = [e for e in env.ctx.tasks.events(task.id) if e.kind == REVISED_EVENT]
    assert [e.payload["revised"] for e in revisions] == [False]
    assert env.chat.execute(_send(env, conv.id, "go ahead")).task.state == TaskState.COMPLETED


def test_answered_questions_are_reviewed_before_running(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = _review_env(home, fake_claude, tmp_path, [ASKING, GOOD])
    conv = env.chat.create_conversation()
    asked = env.chat.execute(_send(env, conv.id, "make a dog", plan=True, review=True))
    assert asked.awaiting_input and "Which breed?" in asked.assistant_message.content
    review = env.chat.execute(_send(env, conv.id, "a corgi"))
    assert review.awaiting_input and review.assistant_message.metadata["review"] is True
    assert review.assistant_message.content.endswith(REVIEW_QUESTION)
    assert len(env.fake.calls()) == 1  # showing the plan needs no runtime call
    done = env.chat.execute(_send(env, conv.id, "go ahead"))
    assert done.task.state == TaskState.COMPLETED and len(env.fake.calls()) == 2


def test_cli_answer_revises_then_runs(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    files = [
        structured(tmp_path, "structured_success.jsonl", f"cli{i}.jsonl", data)
        for i, data in enumerate([BRIEF, CORGI, GOOD])
    ]
    _use(monkeypatch, configured, files[0], FAKE_CLAUDE_SEQUENCE=",".join(files))
    code, out, err = run(capsys, "run", "make a dog", "--plan", "--review")
    assert code == 75, out + err
    task_id = out.split("devflow task answer ")[1].split()[0]

    code, out, err = run(capsys, "task", "answer", task_id, "use a corgi shape")
    assert code == 75, out + err
    assert "revised the plan with your changes" in out
    assert "Make a low-poly corgi" in out and REVIEW_QUESTION in out
    assert len(configured.calls()) == 2

    code, out, err = run(capsys, "task", "answer", task_id, "go ahead")
    assert code == 0, out + err
    assert len(configured.calls()) == 3


def test_api_review_revise_and_go_ahead(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    tmp_path: Path,
) -> None:
    from tests.integration.test_web import H, _wait_task

    files = [
        structured(tmp_path, "structured_success.jsonl", f"api{i}.jsonl", data)
        for i, data in enumerate([BRIEF, CORGI, GOOD])
    ]
    client, runs, _ = client_factory("", FAKE_CLAUDE_SEQUENCE=",".join(files))
    conv = client.post("/api/conversations", json={}, headers=H).json()
    url = f"/api/conversations/{conv['id']}/messages"

    def send(body: dict[str, object]) -> dict[str, object]:
        r = client.post(url, json=body, headers=H)
        assert r.status_code == 202, r.json()
        task_id = r.json()["task"]["id"]
        _wait_task(client, runs, task_id)
        reply: dict[str, object] = client.get(f"/api/conversations/{conv['id']}").json()[
            "messages"
        ][-1]
        return reply

    first = send({"text": "make a dog", "plan": True, "review": True})
    assert first["metadata"]["review"] is True  # type: ignore[index]
    revised = send({"text": "use a corgi shape"})
    assert str(revised["content"]).startswith("Revised the plan with your changes.")
    assert revised["metadata"]["awaiting_input"] is True  # type: ignore[index]
    done = send({"text": "go ahead"})
    assert done["metadata"]["task_state"] == "completed"  # type: ignore[index]
