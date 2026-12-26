"""At the usage limit the work waits for the reset and goes on by itself, as far as the
conversation allows it, also when DevFlow was closed in between."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings
from devflow.core.clock import utcnow
from devflow.domain.enums import TaskState
from devflow.errors import ValidationError
from devflow.orchestrator import limits
from devflow.orchestrator.assistant import UsageLimitError
from devflow.orchestrator.limits import LIMIT_PROMPT, OVER_EVENT, WAIT_EVENT
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.web.app import CLIENT_HEADER, create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude

HOUR = 3600


def _until(check: Callable[[], object], what: str, seconds: float = 60.0) -> None:
    deadline = time.time() + seconds
    while not check():
        assert time.time() < deadline, f"not in time: {what}"
        time.sleep(0.05)


def _answered(client: TestClient, conv: str) -> dict[str, Any]:
    """The conversation, once the answer is in it: it comes a moment after the task's end."""

    def page() -> dict[str, Any]:
        return client.get(f"/api/conversations/{conv}").json()  # type: ignore[no-any-return]

    _until(lambda: page()["messages"][-1]["role"] != "user", "the answer", 20)
    return page()


def _run(path: Path, *, resets_in: float | None = None, said: str = "done", kind: str = "") -> str:
    """One recorded run; with ``resets_in`` it ends at a limit that resets then."""
    start = {"type": "system", "subtype": "init", "session_id": "s1", "permissionMode": "auto"}
    start |= {"model": "claude-haiku-5-5", "apiKeySource": "none"}
    end = {"type": "result", "subtype": "success", "is_error": False, "result": said}
    end |= {"session_id": "s1", "permission_denials": [], "modelUsage": {}}
    lines = [start, end]
    if resets_in is not None:
        kind = kind or "five_hour"
        at = int(time.time() + resets_in)
        window = {kind: {"utilization": 1, "resetsAt": at}}
        info = {"status": "rejected", "rateLimitType": kind, "resetsAt": at}
        lines.insert(1, {"type": "rate_limit_event", "rate_limit_info": info})
        info["unifiedWindows"] = window
        which = "session" if kind == "five_hour" else "weekly"
        end |= {"is_error": True, "result": f"You've hit your {which} limit · resets 3:45pm"}
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return str(path)


@pytest.fixture
def ctx(home: Path) -> AppContext:
    context, _, _ = initialize(home)
    context.settings.intake.enabled = context.assistant.intake.enabled = False
    context.runner.limits.margin = 0.0
    return context


def _plays(ctx: AppContext, fake: FakeClaude, *runs: str) -> None:
    env = fake.env(runs[0], FAKE_CLAUDE_SEQUENCE=",".join(runs))
    adapter = ClaudeCliAdapter(ClaudeCliSettings(executable=str(fake.path)), base_env=env)
    ctx.runtimes = RuntimeRegistry([adapter])
    ctx.runner.registry = ctx.assistant.registry = ctx.runtimes


class Clock:
    """The clock of the waits. ``ahead`` puts it forward, so that no test races a real reset."""

    ahead = 0.0

    def __call__(self) -> datetime:
        return utcnow() + timedelta(seconds=self.ahead)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(limits, "utcnow", clock)
    monkeypatch.setattr(limits, "LOOK_SECONDS", 0.05)
    return clock


@pytest.fixture
def web(ctx: AppContext) -> Iterator[tuple[TestClient, RunManager, str]]:
    manager = RunManager()
    app = create_app(ctx, allowed_hosts={"testserver"}, runs=manager)
    with TestClient(app, headers={CLIENT_HEADER: "test"}) as client:
        yield client, manager, client.post("/api/conversations", json={}).json()["id"]


def _send(client: TestClient, conv: str, **more: object) -> str:
    r = client.post(f"/api/conversations/{conv}/messages", json={"text": "build it", **more})
    assert r.status_code == 202, r.text
    return str(r.json()["task"]["id"])


def _payloads(ctx: AppContext, task_id: str, kind: str) -> list[dict[str, object]]:
    return [e.payload for e in ctx.tasks.events(task_id) if e.kind == kind]


def test_the_work_goes_on_in_the_same_session_after_the_reset(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
    clock: Clock,
) -> None:
    client, _, conv = web
    first = _run(tmp_path / "limit.jsonl", resets_in=HOUR)
    _plays(ctx, fake_claude, first, _run(tmp_path / "done.jsonl", said="all built"))
    shown = client.get(f"/api/conversations/{conv}").json()["conversation"]
    assert shown["limit_windows"] == 3  # on without asking
    task_id = _send(client, conv)
    _until(lambda: _payloads(ctx, task_id, WAIT_EVENT), "the wait")
    page = client.get(f"/api/conversations/{conv}").json()
    assert page["active_task_limit"]["window"] == 2 and page["active_task_limit"]["windows"] == 3
    assert page["active_task"]["state"] == "executing"
    assert len(fake_claude.calls()) == 1  # nothing before the reset
    clock.ahead = HOUR
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.COMPLETED, "the end")
    again = fake_claude.calls()[1]
    argv = [str(a) for a in again["argv"]]  # type: ignore[attr-defined]
    assert argv[argv.index("--resume") + 1] == "s1"
    assert LIMIT_PROMPT in json.dumps(again)
    page = _answered(client, conv)
    assert page["active_task_limit"] is None
    assert "all built" in page["messages"][-1]["content"]
    assert "limit" not in page["messages"][-1]["content"]


def _polite(path: Path, said: str, *, status: str, used: float, resets_in: float = HOUR) -> str:
    """A run in the allowance Claude Code gives at the limit: it says so and ends well."""
    at = int(time.time() + resets_in)
    windows = {
        "five_hour": {"utilization": used, "resetsAt": at},
        "seven_day": {"utilization": 0.4, "resetsAt": at + 80 * HOUR},
    }
    # The kind and the time beside the status are those of the weekly warning.
    info = {"status": status, "rateLimitType": "seven_day", "resetsAt": at + 80 * HOUR}
    info["unifiedWindows"] = windows
    lines = [json.loads(line) for line in Path(_run(path, said=said)).read_text().splitlines()]
    lines.insert(1, {"type": "rate_limit_event", "rate_limit_info": info})
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return str(path)


UNFINISHED = (
    "I built the map.\n```devflow\n"
    '{"summary": "map", "unfinished": [{"point": "the shop", "why": "no time", "blocked": true}]}'
    "\n```"
)


@pytest.mark.parametrize(
    ("said", "used", "now"),
    [
        ("Ho raggiunto il limite di utilizzo: la mappa c'è, manca il negozio.", 1.0, None),
        ("Your usage limit was reached. Done: the map. Left: the shop.", 1.01, None),
        (UNFINISHED, 1.0, None),
        # The run's last report was old: the numbers of now decide.
        ("Mi fermo qui: limite di 5 ore raggiunto.", 0.75, 1.0),
    ],
)
def test_a_run_the_limit_ended_politely_goes_on_too(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
    clock: Clock,
    said: str,
    used: float,
    now: float | None,
) -> None:
    client, _, conv = web
    first = _polite(tmp_path / "polite.jsonl", said, status="allowed_warning", used=used)
    runs = [first, _run(tmp_path / "done.jsonl", said="all built")]
    if now is not None:
        runs.insert(1, _polite(tmp_path / "look.jsonl", "ok", status="allowed", used=now))
    _plays(ctx, fake_claude, *runs)
    task_id = _send(client, conv)
    _until(lambda: _payloads(ctx, task_id, WAIT_EVENT), "the wait")
    assert ctx.tasks.get(task_id).state == TaskState.EXECUTING
    clock.ahead = HOUR
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.COMPLETED, "the end")
    assert LIMIT_PROMPT in json.dumps(fake_claude.calls()[-1])
    assert "all built" in _answered(client, conv)["messages"][-1]["content"]


@pytest.mark.parametrize(
    ("said", "used", "now"),
    [
        ("Everything is built and checked.", 1.0, None),  # it finished within the allowance
        ("The game now has a usage limit for bombs.", 0.4, 0.4),  # about something else
    ],
)
def test_finished_work_does_not_wait_for_a_limit(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
    said: str,
    used: float,
    now: float | None,
) -> None:
    client, _, conv = web
    runs = [_polite(tmp_path / "polite.jsonl", said, status="allowed", used=used)]
    if now is not None:
        runs.append(_polite(tmp_path / "look.jsonl", "ok", status="allowed", used=now))
    _plays(ctx, fake_claude, *runs)
    task_id = _send(client, conv)
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.COMPLETED, "the end")
    assert not _payloads(ctx, task_id, WAIT_EVENT)


def test_work_the_limit_ended_politely_says_what_stopped_it(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
) -> None:
    client, _, conv = web
    said = "Limite di utilizzo raggiunto: manca il negozio."
    _plays(ctx, fake_claude, _polite(tmp_path / "p.jsonl", said, status="allowed", used=1.0))
    task_id = _send(client, conv, limit_windows=1)
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.COMPLETED, "the end")
    message = _answered(client, conv)["messages"][-1]
    assert any("switched off" in w for w in message["metadata"]["warnings"])


@pytest.mark.parametrize(
    "said",
    [
        "You've hit your limit \u00b7 resets 3pm (Europe/Rome)",
        "You\u2019ve hit your org's monthly usage limit",
        "Claude AI usage limit reached|1798262400",
        "You're out of extra usage \u00b7 resets 3pm",
    ],
)
def test_every_wording_of_the_limit_is_known(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path, said: str
) -> None:
    path = Path(_run(tmp_path / "limit.jsonl", resets_in=HOUR))
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    lines[-1]["result"] = said
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    _plays(ctx, fake_claude, str(path))
    conv = ctx.chat.create_conversation()
    turn = ctx.chat.submit(conv.id, "build it", runtime="claude-cli", limit_windows=1)
    ctx.chat.execute(turn)
    assert "switched off for this conversation" in ctx.chat.messages(conv.id)[-1].content


def test_it_uses_only_the_windows_it_was_given(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
) -> None:
    client, _, conv = web
    runs = [_run(tmp_path / f"limit{n}.jsonl", resets_in=n + 1) for n in range(3)]
    _plays(ctx, fake_claude, *runs)
    task_id = _send(client, conv, limit_windows=2)
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.FAILED, "the end")
    assert len(fake_claude.calls()) == 2
    assert len(_payloads(ctx, task_id, WAIT_EVENT)) == 1
    page = _answered(client, conv)
    assert page["conversation"]["limit_windows"] == 2  # kept for the next request
    assert "used the 2 five-hour windows you allow it" in page["messages"][-1]["content"]


@pytest.mark.parametrize(
    ("windows", "kind", "resets_in", "said"),
    [
        (1, "five_hour", 2, "switched off for this conversation"),
        (5, "seven_day", 60 * HOUR, "too far away to wait for it"),
    ],
)
def test_it_stops_at_once_when_it_may_not_wait(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
    windows: int,
    kind: str,
    resets_in: float,
    said: str,
) -> None:
    client, _, conv = web
    _plays(ctx, fake_claude, _run(tmp_path / "limit.jsonl", resets_in=resets_in, kind=kind))
    changed = client.patch(f"/api/conversations/{conv}", json={"limit_windows": windows})
    assert changed.json()["limit_windows"] == windows
    task_id = _send(client, conv)
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.FAILED, "the end")
    assert len(fake_claude.calls()) == 1 and not _payloads(ctx, task_id, WAIT_EVENT)
    page = _answered(client, conv)
    assert said in page["messages"][-1]["content"]


def test_stop_ends_the_wait(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
) -> None:
    client, _, conv = web
    _plays(ctx, fake_claude, _run(tmp_path / "limit.jsonl", resets_in=2 * HOUR))
    task_id = _send(client, conv)
    _until(lambda: _payloads(ctx, task_id, WAIT_EVENT), "the wait")
    started = time.time()
    assert client.post(f"/api/tasks/{task_id}/cancel").status_code == 200
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.CANCELLED, "the stop", 10)
    assert time.time() - started < 5
    assert client.get(f"/api/conversations/{conv}").json()["active_task_limit"] is None


def test_the_wait_survives_a_restart(
    ctx: AppContext, home: Path, fake_claude: FakeClaude, tmp_path: Path, clock: Clock
) -> None:
    first = _run(tmp_path / "limit.jsonl", resets_in=HOUR)
    done = _run(tmp_path / "done.jsonl", said="built after the restart")
    _plays(ctx, fake_claude, first, done)
    headers = {CLIENT_HEADER: "test"}
    with TestClient(create_app(ctx, allowed_hosts={"testserver"}), headers=headers) as client:
        conv = client.post("/api/conversations", json={}).json()["id"]
        task_id = _send(client, conv)
        _until(lambda: _payloads(ctx, task_id, WAIT_EVENT), "the wait")
    assert ctx.tasks.get(task_id).state == TaskState.EXECUTING  # closed, not cancelled
    clock.ahead = HOUR
    later, _, _ = initialize(home)
    later.runner.limits.margin = 0.0
    _plays(later, fake_claude, first, done)
    with TestClient(create_app(later, allowed_hosts={"testserver"}), headers=headers) as client:
        _until(lambda: later.tasks.get(task_id).state == TaskState.COMPLETED, "the end")
        page = _answered(client, conv)
    assert "built after the restart" in page["messages"][-1]["content"]
    assert len(_payloads(later, task_id, WAIT_EVENT)) == 1  # the same window, counted once
    assert len(_payloads(later, task_id, OVER_EVENT)) == 1


def test_the_reading_of_a_request_waits_too(
    ctx: AppContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx.assistant.intake.enabled = True
    conv = ctx.chat.create_conversation()
    turn = ctx.chat.submit(conv.id, "make a dragon", runtime="claude-cli")
    calls = []

    def ask(*_: object, **__: object) -> tuple[dict[str, object], str]:
        calls.append(1)
        if len(calls) == 1:
            raise UsageLimitError("limit", {"resets_at": time.time() + 1})
        return {"kind": "make", "areas": ["modeling"], "english": "Make a dragon."}, "haiku"

    monkeypatch.setattr(ctx.assistant, "ask_model", ask)
    found = ctx.assistant.read(turn.task)  # type: ignore[union-attr]
    assert len(calls) == 2 and found.source == "haiku"


def test_the_number_of_windows_is_checked(ctx: AppContext) -> None:
    conv = ctx.chat.create_conversation()
    for wrong in (0, limits.MAX_WINDOWS + 1):
        with pytest.raises(ValidationError):
            ctx.chat.set_limit_windows(conv.id, wrong)
