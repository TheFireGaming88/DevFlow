"""What 1.1 changed about running work: messages while it runs, the mode of a conversation,
going on in the same session, pictures, helpers, and no time limit."""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext, initialize
from devflow.config.settings import DEFAULT_CONFIG_TOML, ClaudeCliSettings, load_settings
from devflow.domain.enums import TaskState
from devflow.runtimes.base import EventKind, Inbox, RunRequest, RunResult, RuntimeEvent
from devflow.runtimes.claude_cli import NO_AUTO, UNUSED_TOOLS, ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.db import Database
from devflow.storage.deletion import delete_conversation
from devflow.web.app import CLIENT_HEADER, create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
SESSION = "00000000-0000-4000-8000-0000000000aa"


def _lines(
    text: str = "Done.", *, tokens: int = 20_000, extra: list[object] | None = None
) -> list[object]:
    usage = {"input_tokens": 2, "cache_read_input_tokens": tokens, "output_tokens": 5}
    return [
        {
            "type": "system",
            "subtype": "init",
            "session_id": SESSION,
            "model": "claude-haiku-5-5",
            "permissionMode": "auto",
            "apiKeySource": "none",
            "mcp_servers": [],
        },
        *(extra or []),
        {
            "type": "assistant",
            "message": {
                "model": "claude-haiku-5-5",
                "usage": usage,
                "content": [{"type": "text", "text": text}],
            },
            "parent_tool_use_id": None,
        },
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": text,
            "session_id": SESSION,
            "permission_denials": [],
            "modelUsage": {"claude-haiku-5-5": {"inputTokens": 2, "outputTokens": 5}},
        },
    ]


def _stream(tmp_path: Path, name: str, lines: list[object]) -> str:
    path = tmp_path / name
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return str(path)


def _use(ctx: AppContext, fake: FakeClaude, env: dict[str, str], **settings: object) -> None:
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake.path), **settings),  # type: ignore[arg-type]
        base_env=env,
    )
    ctx.runtimes = ctx.runner.registry = ctx.assistant.registry = RuntimeRegistry([adapter])


@pytest.fixture
def ctx(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> AppContext:
    context, _, _ = initialize(home)
    context.settings.intake.enabled = context.assistant.intake.enabled = False
    _use(context, fake_claude, fake_claude.env(_stream(tmp_path, "plain.jsonl", _lines())))
    return context


@pytest.fixture
def web(ctx: AppContext):  # type: ignore[no-untyped-def]
    runs = RunManager()
    app = create_app(ctx, allowed_hosts={"testserver"}, runs=runs)
    with TestClient(app, headers={CLIENT_HEADER: "test"}) as client:
        conv = client.post("/api/conversations", json={}).json()["id"]
        yield client, runs, conv


def _send(
    client: TestClient, conv: str, text: str = "build it", **more: object
) -> dict[str, object]:
    r = client.post(f"/api/conversations/{conv}/messages", json={"text": text, **more})
    assert r.status_code == 202, r.text
    return r.json()  # type: ignore[no-any-return]


def _until(check, what: str, seconds: float = 90.0) -> None:  # type: ignore[no-untyped-def]
    deadline = time.time() + seconds
    while not check():
        assert time.time() < deadline, f"not in time: {what}"
        time.sleep(0.05)


def _argv(fake: FakeClaude, call: int = -1) -> list[str]:
    return [str(a) for a in fake.calls()[call]["argv"]]  # type: ignore[attr-defined]


# --- messages to running work ------------------------------------------------------------


def test_a_live_message_reaches_the_running_task(
    web, ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:  # type: ignore[no-untyped-def]
    client, runs, conv = web
    gate = tmp_path / "gate"
    env = fake_claude.env(_stream(tmp_path, "gated.jsonl", _lines()), FAKE_CLAUDE_GATE=str(gate))
    _use(ctx, fake_claude, env)
    task_id = _send(client, conv)["task"]["id"]  # type: ignore[index]
    _until(lambda: fake_claude.calls(), "the run")
    sent = _send(client, conv, "use blue, not red", live=True)
    assert sent["live"] is True and sent["task"]["id"] == task_id  # type: ignore[index]
    waiting = _send(client, conv, "then a second level")
    assert waiting["queued"] is True

    def live() -> dict[str, object]:
        messages = client.get(f"/api/conversations/{conv}").json()["messages"]
        return next(m for m in messages if m["content"] == "use blue, not red")  # type: ignore[no-any-return]

    _until(lambda: live()["metadata"]["live"] == "read", "the message read")  # type: ignore[index]
    read = [e for e in ctx.tasks.events(task_id) if e.kind == "runtime.message_read"]
    assert [e.payload["message_id"] for e in read] == [live()["id"]]
    gate.touch()
    runs.wait(task_id, timeout=90)
    assert ctx.tasks.get(task_id).state == TaskState.COMPLETED
    _until(lambda: len(fake_claude.calls()) == 2, "the queued request")
    assert "--replay-user-messages" in _argv(fake_claude, 0)


def test_live_without_running_work_is_an_ordinary_request(web, ctx: AppContext) -> None:  # type: ignore[no-untyped-def]
    client, runs, conv = web
    sent = _send(client, conv, "hello", live=True)
    assert sent["queued"] is False and "live" not in sent
    runs.wait(sent["task"]["id"], timeout=90)  # type: ignore[index]


def test_an_old_claude_code_gets_live_messages_in_line(
    web, ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:  # type: ignore[no-untyped-def]
    client, runs, conv = web
    gate = tmp_path / "gate"
    old = (
        "--print --output-format --verbose --model --effort --permission-mode "
        "--permission-prompts --allowedTools --disallowedTools --resume --json-schema "
        "--append-system-prompt --strict-mcp-config --mcp-config --add-dir --tools"
    )
    env = fake_claude.env(
        _stream(tmp_path, "g.jsonl", _lines()), FAKE_CLAUDE_GATE=str(gate), FAKE_CLAUDE_HELP=old
    )
    _use(ctx, fake_claude, env)
    ctx.runtimes.get("claude-cli").describe()
    task_id = _send(client, conv)["task"]["id"]  # type: ignore[index]
    _until(lambda: fake_claude.calls(), "the run")
    assert _send(client, conv, "faster", live=True)["queued"] is True
    gate.touch()
    runs.wait(task_id, timeout=90)
    argv = _argv(fake_claude, 0)
    assert "--input-format" not in argv and "--agents" not in argv


def test_a_message_nobody_read_becomes_the_next_request(ctx: AppContext) -> None:
    conv = ctx.chat.create_conversation()
    turn = ctx.chat.prepare(conv.id, "build it", runtime="claude-cli", model="haiku")
    inbox = Inbox()
    told = ctx.chat.tell(turn.task, "and a door", inbox)
    assert told.task.id == turn.task.id
    assert inbox.close() == [told.user_message.id]
    ctx.tasks.cancel(turn.task.id)
    (late,) = ctx.chat.queue_unread(turn.task.id)
    assert ctx.chat.queue_unread(turn.task.id) == []  # only once
    task = ctx.tasks.get(late)
    assert task.request_text == "and a door" and task.requested_model == "haiku"
    assert [t.id for t in ctx.chat.queued_tasks(conv.id)] == [late]
    message = next(m for m in ctx.chat.messages(conv.id) if m.content == "and a door")
    assert message.task_id == late and message.metadata["live"] == "late"
    # Written when the work had just ended: straight into the line.
    from devflow.chat.service import QueuedTurn

    assert isinstance(ctx.chat.tell(ctx.tasks.get(turn.task.id), "again", inbox), QueuedTurn)


def test_an_unread_message_waits_for_the_run_that_goes_on(
    ctx: AppContext, fake_claude: FakeClaude
) -> None:
    conv = ctx.chat.create_conversation()
    turn = ctx.chat.prepare(conv.id, "build it", runtime="claude-cli")
    ctx.chat.tell(turn.task, "and a door", Inbox())  # DevFlow stopped before it was read
    done = ctx.chat.execute(turn)
    assert done.task.state == TaskState.COMPLETED
    message = next(m for m in ctx.chat.messages(conv.id) if m.content == "and a door")
    assert message.metadata["live"] == "read" and message.task_id == turn.task.id


def test_the_inbox_keeps_each_message_once() -> None:
    inbox = Inbox()
    assert inbox.put("m1", "one") and inbox.put("m1", "one")
    assert inbox.take() is None  # nobody listens yet
    inbox.listen()
    first = inbox.take()
    assert first is not None and inbox.take() is None
    assert not inbox.stop_listening()  # still on its way
    inbox.listen()  # the session ended before it was read: the next one gets it again
    again = inbox.take()
    assert again is first
    assert inbox.mark_read(first.uuid) == "m1" and inbox.mark_read(first.uuid) is None
    assert inbox.stop_listening()
    assert inbox.close() == [] and not inbox.put("m2", "late")


# --- auto mode -----------------------------------------------------------------------------


def test_the_mode_belongs_to_the_conversation(
    web, ctx: AppContext, fake_claude: FakeClaude
) -> None:  # type: ignore[no-untyped-def]
    client, runs, conv = web
    url = f"/api/conversations/{conv}"
    assert client.get(url).json()["conversation"]["permission_mode"] == "auto"
    runs.wait(_send(client, conv)["task"]["id"], timeout=90)  # type: ignore[index]
    argv = _argv(fake_claude)
    assert argv[argv.index("--permission-mode") + 1] == "auto"
    note = argv[argv.index("--append-system-prompt") + 1]
    assert "reviewed automatically" in note and "has to agree" not in note

    assert client.patch(url, json={"permission_mode": "plan"}).status_code == 422
    assert client.patch(url, json={"permission_mode": "acceptEdits"}).status_code == 200
    runs.wait(_send(client, conv)["task"]["id"], timeout=90)  # type: ignore[index]
    argv = _argv(fake_claude)
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert "has to agree" in argv[argv.index("--append-system-prompt") + 1]

    runs.wait(_send(client, conv, permission_mode="auto")["task"]["id"], timeout=90)  # type: ignore[index]
    assert client.get(url).json()["conversation"]["permission_mode"] == "auto"
    other = client.post("/api/conversations", json={}).json()["id"]
    assert (
        client.get(f"/api/conversations/{other}").json()["conversation"]["permission_mode"]
        == "auto"
    )


def test_without_auto_mode_the_run_goes_on_in_accept_edits(
    fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = fake_claude.env(
        _stream(tmp_path, "a.jsonl", _lines()), FAKE_CLAUDE_REFUSES_AUTO="default"
    )
    adapter = ClaudeCliAdapter(ClaudeCliSettings(executable=str(fake_claude.path)), base_env=env)
    events: list[RuntimeEvent] = []

    def run() -> RunResult:
        request = RunRequest(prompt="x", permission_mode="auto")
        return adapter.execute(adapter.validate(request), events.append)

    assert run().status == "succeeded"
    modes = [_argv(fake_claude, i) for i in range(len(fake_claude.calls()))]
    assert [m[m.index("--permission-mode") + 1] for m in modes] == ["auto", "acceptEdits"]
    assert [e.data["message"] for e in events if e.kind == EventKind.WARNING] == [NO_AUTO]
    assert run().status == "succeeded"  # known now: no second try
    assert len(fake_claude.calls()) == 3


# --- the same session, smaller requests -------------------------------------------------------


def test_a_follow_up_goes_on_in_the_same_session(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    conv = ctx.chat.create_conversation()
    ctx.chat.send(conv.id, "make a red door", runtime="claude-cli", model="haiku")
    ctx.chat.send(conv.id, "now a window", runtime="claude-cli", model="haiku")
    first, second = fake_claude.calls()
    assert "--resume" not in first["argv"]  # type: ignore[operator]
    argv = _argv(fake_claude)
    assert argv[argv.index("--resume") + 1] == SESSION
    assert "red door" not in str(second["stdin"])  # the session knows it already
    assert first["argv"][first["argv"].index("--append-system-prompt") + 1] in argv  # type: ignore

    # Another model reads everything again, so it starts with DevFlow's summary instead.
    ctx.chat.send(conv.id, "and a roof", runtime="claude-cli", model="sonnet")
    assert "--resume" not in _argv(fake_claude)
    assert "red door" in str(fake_claude.calls()[-1]["stdin"])


def test_a_long_or_old_session_is_not_continued(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    conv = ctx.chat.create_conversation()
    long = _stream(tmp_path, "long.jsonl", _lines(tokens=150_000))
    _use(ctx, fake_claude, fake_claude.env(long))
    ctx.chat.send(conv.id, "one", runtime="claude-cli")
    _use(ctx, fake_claude, fake_claude.env(_stream(tmp_path, "s.jsonl", _lines())))
    ctx.chat.send(conv.id, "two", runtime="claude-cli")
    assert "--resume" not in _argv(fake_claude)
    with ctx.db.transaction() as conn:
        conn.execute("UPDATE execution_sessions SET ended_at = '2026-01-01T00:00:00.000+00:00'")
    ctx.chat.send(conv.id, "three", runtime="claude-cli")
    assert "--resume" not in _argv(fake_claude)
    ctx.chat.send(conv.id, "four", runtime="claude-cli")
    assert "--resume" in _argv(fake_claude)


def test_a_session_that_is_gone_is_started_again(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    conv = ctx.chat.create_conversation()
    ctx.chat.send(conv.id, "make a red door", runtime="claude-cli")
    gone = _stream(
        tmp_path,
        "gone.jsonl",
        [
            {
                "type": "result",
                "subtype": "error_during_execution",
                "is_error": True,
                "num_turns": 0,
                "errors": [f"No conversation found with session ID: {SESSION}"],
                "session_id": "x",
            }
        ],
    )
    ok = _stream(tmp_path, "ok.jsonl", _lines("Here is the window."))
    fake_claude.record.unlink()
    _use(ctx, fake_claude, fake_claude.env(FAKE_CLAUDE_SEQUENCE=f"{gone},{ok}"))
    turn = ctx.chat.send(conv.id, "now a window", runtime="claude-cli")
    assert turn.task.state == TaskState.COMPLETED
    assert turn.assistant_message.content == "Here is the window."
    tried, fresh = fake_claude.calls()
    assert "--resume" in tried["argv"] and "--resume" not in fresh["argv"]  # type: ignore[operator]
    assert "red door" in str(fresh["stdin"])


def test_the_report_block_is_for_devflow_only(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    report = {"summary": "Built a door.", "checks": [{"name": "opens", "status": "failed"}]}
    text = f"The door is there.\n\n```devflow\n{json.dumps(report)}\n```"
    _use(ctx, fake_claude, fake_claude.env(_stream(tmp_path, "r.jsonl", _lines(text))))
    turn = ctx.chat.send(
        ctx.chat.create_conversation().id, "a door", runtime="claude-cli", model="haiku"
    )
    assert turn.assistant_message.content == "The door is there."
    outcome = ctx.tasks.outcome(turn.task.id)
    assert outcome is not None and outcome.summary == "Built a door."
    assert outcome.validation.checks_failed == ["runtime reported failed: opens"]
    texts = [e.payload["text"] for e in ctx.tasks.events(turn.task.id) if e.kind == "runtime.text"]
    assert texts == ["The door is there."]


def test_requests_leave_out_what_is_never_used(ctx: AppContext, fake_claude: FakeClaude) -> None:
    ctx.chat.send(ctx.chat.create_conversation().id, "x", runtime="claude-cli", model="opus")
    argv = _argv(fake_claude)
    denied = argv[argv.index("--disallowedTools") :]
    assert set(UNUSED_TOOLS) <= set(denied)
    assert not {"Agent", "Task", "Skill", "SendMessage"} & set(denied)
    assert argv[argv.index("--autocompact") + 1] == "100000"
    helpers = json.loads(argv[argv.index("--agents") + 1])
    assert {n: h["model"] for n, h in helpers.items()} == {
        "worker": "sonnet",
        "helper": "haiku",
        "Explore": "haiku",
    }
    assert "You are the architect of this work" in argv[argv.index("--append-system-prompt") + 1]
    ctx.runner.workers = False
    ctx.chat.send(ctx.chat.create_conversation().id, "x", runtime="claude-cli", model="opus")
    assert "--agents" not in _argv(fake_claude)


# --- pictures ---------------------------------------------------------------------------------


def _capture(data: bytes, media_type: str = "image/png") -> object:
    source = {"type": "base64", "media_type": media_type, "data": base64.b64encode(data).decode()}
    content = [{"type": "text", "text": "captured"}, {"type": "image", "source": source}]
    block = {"type": "tool_result", "tool_use_id": "t1", "content": content}
    return {"type": "user", "message": {"role": "user", "content": [block]}}


def test_captures_are_kept_and_shown(
    web, ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:  # type: ignore[no-untyped-def]
    client, runs, conv = web
    svg = _capture(b"<svg onload='x'/>", "image/svg+xml")
    disguised = _capture(b"<html>", "image/png")
    lines = _lines(extra=[_capture(PNG), _capture(PNG), svg, disguised])
    _use(ctx, fake_claude, fake_claude.env(_stream(tmp_path, "img.jsonl", lines)))
    task_id = str(_send(client, conv)["task"]["id"])  # type: ignore[index]
    runs.wait(task_id, timeout=90)

    (image,) = ctx.images.for_task(task_id)  # the same picture once, and only real ones
    shown = client.get(f"/api/images/{image.id}")
    assert shown.content == PNG and shown.headers["content-type"] == "image/png"
    assert "sandbox" in shown.headers["content-security-policy"]
    results = [e.payload for e in ctx.tasks.events(task_id) if e.kind == "runtime.tool_result"]
    assert [r.get("images") for r in results] == [[image.id], [image.id], [], []]
    assert base64.b64encode(PNG).decode() not in json.dumps(results)
    messages = client.get(f"/api/conversations/{conv}").json()["messages"]
    assert messages[-1]["images"] == [image.id]

    path = ctx.images.path_of(image)
    assert path.is_file()
    delete_conversation(ctx.db, conv)
    assert not path.exists() and client.get(f"/api/images/{image.id}").status_code == 404


# --- time and old settings -----------------------------------------------------------------------


def test_work_has_no_time_limit_unless_one_is_set(fake_claude: FakeClaude, tmp_path: Path) -> None:
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)), base_env=fake_claude.env()
    )
    assert adapter.settings.timeout_seconds == 0
    env = adapter.child_env(effort_requested=False)
    assert env["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] == "0"
    assert env["CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT"] == "0"


def test_a_1_0_configuration_follows_once(home: Path) -> None:
    initialize(home)
    old = DEFAULT_CONFIG_TOML
    for new, before in (
        ('permission_mode = "auto"', 'permission_mode = "acceptEdits"'),
        (
            "timeout_seconds = 0            # 0: a task works as long as it needs",
            "timeout_seconds = 1800         # waiting for your approval does not count",
        ),
        (
            "wait_seconds = 0               # how long a task waits to start (0: as long as it "
            "takes)",
            "wait_seconds = 1800            # how long a task waits to start before it fails",
        ),
    ):
        assert new in old
        old = old.replace(new, before)
    old = old.replace("port = 8765", "port = 9100")  # the user's own change
    config = home / "config.toml"
    config.write_text(old, encoding="utf-8")
    (home / "devflow.db").unlink()
    for extra in home.glob("devflow.db-*"):
        extra.unlink()
    Database(home / "devflow.db").migrate(target=17)

    ctx, applied, _ = initialize(home)
    assert applied[0] == 18
    assert ctx.settings.claude_cli.permission_mode == "auto"
    assert ctx.settings.claude_cli.timeout_seconds == 0
    assert ctx.settings.execution.wait_seconds == 0 and ctx.settings.web.port == 9100
    assert (home / "backups" / "config-1.0.toml").read_text(encoding="utf-8") == old

    # What the user chooses afterwards stays.
    config.write_text(old, encoding="utf-8")
    initialize(home)
    assert load_settings(home).claude_cli.permission_mode == "acceptEdits"


def test_tokens_of_a_continued_session_count_once(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    def answer(name: str, *reads: int) -> str:
        lines = _lines()
        result = lines.pop()
        for n in reads:  # the CLI reports the session's running total each time
            usage = {"claude-haiku-5-5": {"inputTokens": 2, "cacheReadInputTokens": n}}
            lines.append({**result, "modelUsage": usage})  # type: ignore[dict-item]
        return _stream(tmp_path, name, lines)

    conv = ctx.chat.create_conversation()
    _use(ctx, fake_claude, fake_claude.env(answer("one.jsonl", 100, 250)))
    first = ctx.chat.send(conv.id, "one", runtime="claude-cli").task.id
    _use(ctx, fake_claude, fake_claude.env(answer("two.jsonl", 400)))
    second = ctx.chat.send(conv.id, "two", runtime="claude-cli").task.id
    assert "--resume" in _argv(fake_claude)
    read = [ctx.tasks.token_totals(t)["claude-haiku-5-5"]["cache_read"] for t in (first, second)]
    assert read == [250, 150]
