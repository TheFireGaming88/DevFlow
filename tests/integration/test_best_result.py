"""From a request to the best result: the points it asks for, the tools and guides its areas
bring, and going on with what was left unfinished."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings
from devflow.domain.enums import SessionState, TaskState
from devflow.mobile import actions
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import sessions as sessions_repo
from devflow.web.app import create_app
from tests.conftest import FakeClaude

REQUEST = "Fai un trailer del gioco: 20 secondi, verticale, con musica"
INTAKE = {
    "language": "it",
    "kind": "make",
    "english": "Make a trailer of the game: 20 seconds, vertical, with music",
    "asked": ["Trailer del gioco", "Dura 20 secondi", "Formato verticale", "Ha la musica"],
    "areas": ["video", "audio"],
    "searches": [],
}


def answer(text: str, **report: Any) -> str:
    return f"{text}\n\n```devflow\n{json.dumps(report)}\n```"


class Bench:
    def __init__(self, ctx: AppContext, claude: FakeClaude, tmp: Path) -> None:
        self.ctx, self.claude, self.tmp = ctx, claude, tmp
        root = tmp / "game"
        root.mkdir()
        with ctx.db.transaction() as conn:
            self.project = projects_repo.create(conn, "game", root_path=str(root)).id
        self.conversation = ctx.chat.create_conversation(project=self.project).id
        self.intake: dict[str, Any] = INTAKE
        self.more: dict[str, str] = {}  # for the fake claude

    def send(self, request: str, *answers: str | dict[str, Any]) -> Any:
        """One message; every run of Claude for it gives the next answer."""
        ctx, files = self.ctx, []
        for given in answers:
            session = "session-1"
            end = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1}
            end |= {"session_id": session, "permission_denials": []}
            end |= given if isinstance(given, dict) else {"result": given}
            start = {"type": "system", "subtype": "init", "session_id": session, "tools": []}
            said = {"role": "assistant", "content": [], "usage": {"input_tokens": 9000}}
            told = {"type": "assistant", "session_id": session, "message": said}
            path = self.tmp / f"answer-{len(list(self.tmp.glob('answer-*')))}.jsonl"
            path.write_text(
                "".join(f"{json.dumps(line)}\n" for line in (start, told, end)), encoding="utf-8"
            )
            files.append(str(path))
        self.claude.record.unlink(missing_ok=True)
        env = {**self.claude.env("outcome_schema_success.jsonl")}
        env["FAKE_CLAUDE_SEQUENCE"] = ",".join(files)
        env["FAKE_CLAUDE_INTAKE"] = json.dumps(self.intake)
        env |= self.more
        adapter = ClaudeCliAdapter(
            ClaudeCliSettings(executable=str(self.claude.path)), base_env=env
        )
        registry = RuntimeRegistry([adapter])
        ctx.runtimes = ctx.runner.registry = ctx.assistant.registry = registry
        return ctx.chat.send(self.conversation, request, runtime="claude-cli")


@pytest.fixture
def bench(home: Path, tmp_path: Path, fake_claude: FakeClaude) -> Bench:
    context, _, _ = initialize(home)
    return Bench(context, fake_claude, tmp_path)


def option(call: dict[str, Any], name: str) -> str:
    args = call["argv"]
    return str(args[args.index(name) + 1])


def servers_of(call: dict[str, Any]) -> dict[str, Any]:
    config = call["mcp_config"]
    return dict(config["content"]["mcpServers"]) if config else {}


def test_the_points_and_the_aim_reach_the_model(bench: Bench) -> None:
    turn = bench.send(REQUEST, answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    prompt = call["stdin"]
    assert "1. Trailer del gioco\n2. Dura 20 secondi" in prompt
    assert "# Aim for the best result" in prompt and REQUEST in prompt
    assert "You are the director" in prompt
    assert bench.ctx.tasks.get(turn.task.id).state == TaskState.COMPLETED


def test_an_area_brings_its_guide_its_tools_and_the_critic(bench: Bench) -> None:
    bench.send(REQUEST, answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    servers = servers_of(call)
    media = servers["devflow_media"]
    assert media["args"][-4:-1] == ["mcp-server", "media", "--folder"]
    assert media["args"][-1] == str(bench.tmp / "game")
    assert media["env"]["DEVFLOW_MEDIA_ASK"] == "0"  # auto mode
    assert "mcp__devflow_media__*" in " ".join(call["argv"])
    note = option(call, "--append-system-prompt")
    assert (
        "devflow-sound-design, devflow-video-director, devflow-watching" in note
        and "`critic`" in note
    )
    critic = json.loads(option(call, "--agents"))["critic"]
    assert "pictures of the user" in critic["prompt"]
    assert "paths of the user's pictures" in note  # helpers get what the work is measured by
    assert "mcp__devflow_maya__maya_run_script" in critic["disallowedTools"]

    # A question in the same conversation keeps the tools: a session must not lose them.
    bench.intake = {**INTAKE, "kind": "question", "areas": ["programming"], "asked": []}
    bench.send("Quanto dura adesso il trailer e quali parti del gioco si vedono?", "20 secondi.")
    (call,) = bench.claude.calls()
    assert "devflow_media" in servers_of(call)
    assert option(call, "--resume") == "session-1"
    assert "Aim for the best result" not in call["stdin"]


def test_code_work_gets_a_reviewer_and_no_critic(bench: Bench) -> None:
    bench.intake = {**INTAKE, "kind": "change", "areas": ["programming"], "asked": []}
    bench.send("Correggi il bug del negozio", "Corretto.")
    (call,) = bench.claude.calls()
    assert "devflow_media" not in servers_of(call)
    helpers = json.loads(option(call, "--agents"))
    assert "critic" not in helpers
    assert {"Edit", "Write"} <= set(helpers["reviewer"]["disallowedTools"])
    assert "devflow-code-craft" in option(call, "--append-system-prompt")
    assert "Aim for the best result" not in call["stdin"]


def test_unfinished_points_are_finished_in_the_same_session(bench: Bench) -> None:
    left = [
        {"point": "Ha la musica", "why": "not made yet", "blocked": False},
        {"point": "Logo", "why": "the user has the file", "blocked": True},
    ]
    turn = bench.send(
        REQUEST,
        answer("Prima parte.", summary="half", decisions=["120 bpm"], unfinished=left),
        answer("Tutto pronto.", summary="whole", unfinished=left[1:]),
    )
    first, second = bench.claude.calls()
    assert "--resume" not in first["argv"] and option(second, "--resume") == "session-1"
    assert "- Ha la musica (not made yet)" in second["stdin"] and "Logo" not in second["stdin"]
    assert turn.assistant_message.content.startswith("Tutto pronto.")
    task = bench.ctx.tasks.get(turn.task.id)
    outcome = bench.ctx.tasks.outcome(task.id)
    assert task.state == TaskState.COMPLETED and outcome is not None
    assert outcome.summary == "whole" and "120 bpm" in outcome.decisions
    assert outcome.open_issues == ["Logo: the user has the file"]
    with bench.ctx.db.read() as conn:
        states = [s.state for s in sessions_repo.list_for_task(conn, task.id)]
    assert states == [SessionState.COMPLETED, SessionState.COMPLETED]


def test_a_hole_in_the_written_code_is_closed_before_the_answer(bench: Bench) -> None:
    server = bench.tmp / "game" / "src" / "server"
    server.mkdir(parents=True)
    hole = "Pay.OnServerEvent:Connect(function(player, sum)\n\tdata.coins += sum\nend)\n"
    (server / "Old.luau").write_text(hole)
    os.utime(server / "Old.luau", (1, 1))  # not written by this task
    fine = "Pay.OnServerEvent:Connect(function(player, id)\n\tShop.buy(player, id)\nend)\n"
    bench.more["FAKE_CLAUDE_WRITES"] = json.dumps(
        {"1": {"src/server/Pay.luau": hole}, "2": {"src/server/Pay.luau": fine}}
    )
    bench.send(REQUEST, answer("Fatto.", summary="done"), answer("Chiuso.", summary="closed"))
    first, second = bench.claude.calls()
    assert "src/server/Pay.luau:1: the server takes `sum`" in second["stdin"]
    assert "Old.luau" not in second["stdin"] and "OnServerEvent" not in first["stdin"]


def test_what_was_made_is_shown_and_nothing_else(bench: Bench) -> None:
    turn = bench.send(REQUEST, answer("Fatto.", summary="done"))
    task, game = turn.task, bench.tmp / "game"
    (game / "media").mkdir()
    for name in ("clip.mp4", "trailer.mp4", "music.wav", "cover.png", "secret.png"):
        (game / "media" / name).write_bytes(name.encode() * 10)
    for file, used in (
        ("media/clip.mp4", []),
        ("media/trailer.mp4", ["media/clip.mp4"]),
        ("media/music.wav", []),
        ("media/cover.png", []),
        ("media/gone.mp4", []),
        ("../outside.png", []),
    ):
        bench.ctx.tasks.add_event(task.id, "media.made", {"file": file, "used": used})
    client = TestClient(create_app(bench.ctx, allowed_hosts={"testserver"}))
    shown = client.get(f"/api/conversations/{bench.conversation}").json()["messages"]
    assert shown[0]["metadata"]["asked"] == INTAKE["asked"]
    made = shown[-1]["made"]
    assert [(m["name"], m["kind"]) for m in made] == [
        ("media/trailer.mp4", "video"),
        ("media/music.wav", "sound"),
        ("media/cover.png", "picture"),
    ]
    whole = client.get(made[0]["url"])
    assert whole.content == b"trailer.mp4" * 10 and whole.headers["content-type"] == "video/mp4"
    part = client.get(made[0]["url"], headers={"Range": "bytes=11-21"})
    assert part.status_code == 206 and part.content == b"trailer.mp4"
    other = made[0]["url"].rsplit("/", 1)[0]
    assert client.get(f"{other}/media%2Fsecret.png").status_code == 404
    # Once the answer names the finished ones, only those are shown.
    absolute = str(game / "media" / "trailer.mp4")
    files = [absolute, "media/cover.png", "media/gone.mp4", "init.server.lua"]
    bench.send(REQUEST, answer("Fatto.", summary="done", made=files))
    (*_, last) = client.get(f"/api/conversations/{bench.conversation}").json()["messages"]
    assert [m["name"] for m in last["made"]] == ["media/trailer.mp4", "media/cover.png"]
    # The phone gets the picture too.
    (picture,) = actions.image_ids(bench.ctx, task.id)
    assert actions.image(bench.ctx, picture) == ("image/png", game / "media" / "cover.png")


def test_going_on_ends_without_progress_and_survives_a_failure(bench: Bench) -> None:
    stuck = answer("Quasi.", unfinished=[{"point": "Ha la musica", "why": "no idea"}])
    bench.send(REQUEST, stuck, stuck, stuck, stuck)
    assert len(bench.claude.calls()) == 2

    broken = {"subtype": "error_during_execution", "is_error": True, "result": "broke"}
    turn = bench.send(REQUEST, stuck, broken)
    assert len(bench.claude.calls()) == 2
    task = bench.ctx.tasks.get(turn.task.id)
    assert task.state == TaskState.COMPLETED  # what was made before still counts
    assert turn.assistant_message.content.startswith("Quasi.")
    with bench.ctx.db.read() as conn:
        states = [s.state for s in sessions_repo.list_for_task(conn, task.id)]
    assert states == [SessionState.COMPLETED, SessionState.FAILED]
