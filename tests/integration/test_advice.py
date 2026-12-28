"""The advice on model and effort: asked in the conversation, used only with a yes."""

from __future__ import annotations

import json

import pytest

from devflow.app_context import AppContext
from devflow.orchestrator.advice import advise, named
from devflow.orchestrator.intake import Intake
from tests.conftest import FakeClaude
from tests.integration.test_skill_manager import (  # noqa: F401  (fixtures)
    INTAKE,
    _answer_when_asked,
    _send,
    _use,
    ctx,
    web,
)

JUDGED = {
    **INTAKE,
    "searches": [],
    "difficulty": "simple",
    "difficulty_why": "Un solo script con una regola nota.",
}


@pytest.fixture
def judged(ctx: AppContext, fake_claude: FakeClaude) -> AppContext:  # noqa: F811
    env = fake_claude.env("outcome_schema_success.jsonl")
    env["FAKE_CLAUDE_INTAKE"] = json.dumps(JUDGED)
    _use(ctx, fake_claude, env)
    return ctx


def _ran_with(fake: FakeClaude) -> tuple[str, str]:
    argv = fake.calls()[-1]["argv"]
    return argv[argv.index("--model") + 1], argv[argv.index("--effort") + 1]


@pytest.mark.parametrize("yes", [True, False])
def test_the_user_decides(judged: AppContext, web, fake_claude: FakeClaude, yes: bool) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client, runs, conv, _ = web
    models = client.get("/api/status").json()["models"]
    assert (models["default_model"], models["default_effort"]) == ("opus", "high")
    task = _send(client, conv)  # nothing chosen: Opus with high effort
    asked = _answer_when_asked(client, yes)
    assert asked["target"] == "Sonnet, impegno medio" and asked["category"] == "choice"
    text = str(asked["description"])
    assert "Opus, impegno alto" in text and "Un solo script con una regola nota." in text
    assert asked["resolution_hint"]["advice"]["chosen"] == ["opus", "high"]  # type: ignore[index]
    runs.wait(task, timeout=60)
    ran = ("sonnet", "medium") if yes else ("opus", "high")
    assert _ran_with(fake_claude) == ran
    r = client.post(f"/api/conversations/{conv}/messages", json={"text": "vai avanti"})
    runs.wait(r.json()["task"]["id"], timeout=60)  # goes on with the same, without a question
    assert len(fake_claude.calls()) == 2 and _ran_with(fake_claude) == ran


def test_always_never_and_a_fitting_choice_do_not_ask(
    judged: AppContext,
    web,  # noqa: F811
    fake_claude: FakeClaude,  # type: ignore[no-untyped-def]
) -> None:
    client, runs, conv, _ = web
    for sent, ran in (
        ({"advice": "always"}, ("sonnet", "medium")),
        ({"advice": "never"}, ("opus", "high")),
        ({"model": "sonnet", "effort": "medium"}, ("sonnet", "medium")),
    ):
        runs.wait(_send(client, conv, **sent), timeout=60)
        assert _ran_with(fake_claude) == ran
    assert client.get("/api/approvals").json() == []


def test_without_an_answer_the_users_choice_counts(
    judged: AppContext,
    web,  # noqa: F811
    fake_claude: FakeClaude,  # type: ignore[no-untyped-def]
) -> None:
    client, runs, conv, _ = web
    object.__setattr__(judged.chat.advice, "wait_minutes", 0.01)
    runs.wait(_send(client, conv), timeout=60)
    assert _ran_with(fake_claude) == ("opus", "high")


def test_the_table() -> None:
    def of(level: str, *areas: str) -> tuple[str, str] | None:
        found = advise(Intake(difficulty=level, areas=list(areas)), "opus", "high")
        return (found.model, found.effort) if found else None

    assert of("light") == ("haiku", "medium") and of("normal", "programming") == ("sonnet", "high")
    assert of("normal", "modeling_3d") == ("opus", "medium")
    assert of("hard") is None and of("extreme") == ("opus", "xhigh") and of("") is None
    assert advise(Intake(difficulty="hard"), "haiku", None) is not None
    assert advise(Intake(difficulty="hard"), "claude-opus-5-5", "high") is None
    assert named(None, None, italian=True) == "Modello predefinito"
