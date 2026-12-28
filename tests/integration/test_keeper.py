"""Roblox Studio and Maya stay within reach: the keeper, the healing link, the patience."""

import contextlib
import json
import os
import signal
import socket
import sys
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.capabilities import keeper as keeper_mod
from devflow.capabilities import service as capability_service
from devflow.capabilities.apps import ROBLOX, Prepared
from devflow.capabilities.keeper import (
    CLOSED,
    CONNECTED,
    OFF,
    WAITING,
    Keeper,
    end_leftovers,
    port_of,
)
from devflow.core.processes import Program, own_command, programs
from devflow.mcp import maya_port, maya_startup, studio_link, studio_proxy
from devflow.mcp.client import Connection
from devflow.mcp.studio_link import Studio, anyone
from devflow.mcp.studio_proxy import StudioProxy, shorter
from devflow.storage.repositories import capabilities as capabilities_repo
from devflow.storage.repositories import projects as projects_repo
from tests.fakes.fake_maya import FakeMaya

FAKE_MCP = Path(__file__).resolve().parent.parent / "fakes" / "fake_mcp.py"
STUDIO = Program(50, 1, "robloxstudiobeta.exe")


def fake(mode: str, copies: Path) -> dict[str, Any]:
    return {"command": sys.executable, "args": [str(FAKE_MCP), mode, str(copies)]}


@pytest.fixture
def ctx(home: Path, tmp_path: Path) -> AppContext:
    context, _, _ = initialize(home)
    with context.db.transaction() as conn:
        for name in ("game", "other"):
            (tmp_path / name).mkdir()
            projects_repo.create(conn, name, root_path=str(tmp_path / name))
    return context


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(studio_link, "AGAIN", 0.02)
    monkeypatch.setattr(studio_link, "PATIENCE", 6.0)
    monkeypatch.setattr(studio_link, "RESTART", 0.2)
    monkeypatch.setattr(studio_link, "studio_open", lambda: True)


def connect(ctx: AppContext, monkeypatch: pytest.MonkeyPatch, definition: dict[str, Any]) -> None:
    monkeypatch.setattr(capability_service, "prepare", lambda app, **kw: Prepared(definition))
    ctx.capabilities.connect_app("game", "roblox-studio", test=False)


def look_after(ctx: AppContext, home: Path, running: list[Program]) -> tuple[Keeper, list[float]]:
    now = [0.0]
    return Keeper(ctx.capabilities, home, look=lambda: running, clock=lambda: now[0]), now


# --- the keeper ----------------------------------------------------------------------


def test_nothing_is_started_for_who_does_not_use_studio(ctx: AppContext, home: Path) -> None:
    keeper, _ = look_after(ctx, home, [STUDIO])
    keeper.step()
    assert keeper.state == {"studio": OFF, "maya": OFF} and keeper._link is None


def test_studio_stays_connected_while_it_is_open(
    ctx: AppContext, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copies = tmp_path / "copies"
    connect(ctx, monkeypatch, fake("late", copies))
    running: list[Program] = []
    keeper, _ = look_after(ctx, home, running)
    try:
        keeper.step()
        assert keeper.state["studio"] == CLOSED and not copies.exists()
        running.append(STUDIO)
        seen = []
        for _ in range(5):
            keeper.step()
            seen.append(keeper.state["studio"])
        assert seen == [WAITING] * 3 + [CONNECTED] * 2
        assert copies.read_text() == "x"  # one program, kept running
        running.clear()
        keeper.step()
        assert keeper.state["studio"] == CLOSED and keeper._link is None
    finally:
        keeper.stop()


def test_a_program_that_never_finds_studio_is_started_afresh(
    ctx: AppContext, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copies = tmp_path / "copies"
    connect(ctx, monkeypatch, fake("stale", copies))
    keeper, now = look_after(ctx, home, [STUDIO])
    try:
        keeper.step()
        now[0] = keeper_mod.FIRST_RESTART - 1
        keeper.step()
        assert copies.read_text() == "x" and keeper.state["studio"] == WAITING
        now[0] = keeper_mod.FIRST_RESTART + 1
        keeper.step()  # ends it
        keeper.step()
        assert copies.read_text() == "xx" and keeper.state["studio"] == CONNECTED
    finally:
        keeper.stop()


def test_it_restarts_less_and_less_often(
    ctx: AppContext, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copies = tmp_path / "copies"
    connect(ctx, monkeypatch, fake("nothing-open", copies))
    ended: list[int] = []
    monkeypatch.setattr(keeper_mod, "end_leftovers", lambda running: ended.append(1))
    keeper, now = look_after(ctx, home, [STUDIO])
    try:
        for second in range(0, 600, 5):
            now[0] = second
            keeper.step()
        assert 4 <= len(copies.read_text()) <= 6
        assert ended  # and what holds Studio's place is looked for
    finally:
        keeper.stop()


def test_only_copies_that_nobody_owns_are_ended(monkeypatch: pytest.MonkeyPatch) -> None:
    killed: list[tuple[int, int]] = []
    monkeypatch.setattr(keeper_mod.os, "kill", lambda pid, how: killed.append((pid, how)))
    running = [
        Program(1, 0, "explorer.exe"),
        Program(10, 1, "claude.exe"),
        Program(11, 10, "cmd.exe"),
        Program(12, 11, "studiomcp.exe"),  # Claude Desktop's
        Program(20, 999, "studiomcp.exe"),  # its starter is gone
        Program(30, 998, "cmd.exe"),
        Program(31, 30, "studiomcp.exe"),  # started by a shell whose starter is gone
        Program(40, 999, "something.exe"),
    ]
    assert end_leftovers(running) == [20, 31]
    assert killed == [(20, signal.SIGTERM), (31, signal.SIGTERM)]


def test_the_programs_of_this_computer_are_listed() -> None:
    import os

    here = next(p for p in programs() if p.pid == os.getpid())
    assert "python" in here.name or "pytest" in here.name
    assert here.parent == os.getppid()


# --- the healing link ----------------------------------------------------------------


def call(proxy: StudioProxy, name: str, **args: Any) -> tuple[str, bool]:
    done = proxy.call(name, args, threading.Event(), lambda said: None)
    return done["content"][0]["text"], bool(done.get("isError"))


def test_a_read_is_done_again_and_a_change_is_not(tmp_path: Path) -> None:
    proxy = StudioProxy(fake("dies", tmp_path / "a"))
    try:
        assert {t["name"] for t in proxy.tools} >= {"script_read", "execute_luau"}
        assert call(proxy, "script_read") == ("read by copy 2", False)
    finally:
        proxy.close()
    proxy = StudioProxy(fake("dies", tmp_path / "b"))
    try:
        said, failed = call(proxy, "execute_luau", code="x")
        assert failed and "look before you repeat it" in said and "Dino Mine" in said
        assert not call(proxy, "execute_luau", code="x")[1]
    finally:
        proxy.close()


@pytest.mark.parametrize("mode", ["late", "stale"])
def test_studio_gets_time_to_come_back(mode: str, tmp_path: Path) -> None:
    proxy = StudioProxy(fake(mode, tmp_path / "copies"))
    try:
        assert "Dino Mine" in call(proxy, "list_roblox_studios")[0]
    finally:
        proxy.close()
    studio = Studio(fake(mode, tmp_path / "copies2"))
    try:
        studio.choose(None)
    finally:
        studio.close()


def test_when_studio_stays_away_claude_is_told_what_to_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(studio_link, "PATIENCE", 0.3)
    proxy = StudioProxy(fake("nothing-open", tmp_path / "copies"))
    try:
        said, failed = call(proxy, "list_roblox_studios")
        assert failed and "studio_wait" in said
    finally:
        proxy.close()


def test_the_link_runs_as_its_own_program(home: Path, tmp_path: Path) -> None:
    link = Connection(
        {
            **own_command("mcp-server", "studio-link"),
            "env": {
                "DEVFLOW_HOME": str(home),
                "DEVFLOW_STUDIO_SERVER": json.dumps(fake("dies", tmp_path / "copies")),
            },
        }
    )
    try:
        assert {t["name"] for t in link.tools()} >= {"script_read", "execute_luau"}
        said, failed = link.call("list_roblox_studios", {}, 60)
        assert not failed and "Dino Mine" in said
    finally:
        link.close()


def test_long_answers_are_cut_and_repeated_lines_told_once() -> None:
    def said(name: str, text: str) -> str:
        whole = {
            "content": [{"type": "text", "text": text}, {"type": "image", "data": "i"}],
            "structuredContent": {"again": text},
        }
        out = shorter(name, whole)
        assert out["content"][1] == {"type": "image", "data": "i"}
        assert "structuredContent" not in out
        return str(out["content"][0]["text"])

    long = said("search_game_tree", "a" * 50_000)
    assert len(long) < 12_200 and "ask for a smaller part" in long
    assert said("script_read", "b" * 30_000) == "b" * 30_000  # a script is needed whole
    assert said("get_console_output", "tick\n" * 9 + "boom") == "tick  [9 times]\nboom"
    many = "\n".join(f"line {n}" for n in range(9000))
    assert said("get_console_output", many).endswith("line 8999")


@pytest.mark.parametrize(
    ("said", "open_"),
    [
        ('{"studios": [{"id": "1", "name": "a"}]}', True),
        ('{"studios": []}', False),
        ("", False),
        ("Place1 (id 7)", True),
        ("No Roblox Studio instances are connected", False),
        ("Studio is not connected", False),
    ],
)
def test_whether_anyone_is_there(said: str, open_: bool) -> None:
    assert anyone(said) is open_


# --- every project, and Maya ---------------------------------------------------------


def test_an_application_connected_once_is_connected_everywhere(
    ctx: AppContext, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connect(ctx, monkeypatch, fake("ok", tmp_path / "copies"))
    look = ctx.runner.programs
    with ctx.db.read() as conn:
        other = projects_repo.find(conn, "other")
    task: Any = SimpleNamespace(project_id=other.id, id="t", conversation_id=None)

    def here() -> list[bool]:
        with ctx.db.read() as conn:
            caps = capabilities_repo.list_all(conn, project_id=other.id)
        return [c.enabled for c in caps if c.name == ROBLOX.server]

    look._as_elsewhere(task, ["Roblox Studio"])
    assert here() == [True]
    with ctx.db.read() as conn:
        cap = capabilities_repo.list_all(conn, project_id=other.id)[0]
    ctx.capabilities.disable(cap.id)
    look._as_elsewhere(task, ["Roblox Studio"])
    assert here() == [False]  # switched off here: it stays off


def test_maya_opens_its_port_by_itself_until_the_user_says_no(home: Path, tmp_path: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    maya = tmp_path / "maya"
    for version in ("2026", "2027"):
        (maya / version / "prefs").mkdir(parents=True)
    maya_startup.remember(home, "2026", False)
    assert maya_startup.keep_on(home, folder=maya) == ["2027"]
    file = maya / "2027" / "scripts" / "userSetup.py"
    assert "_devflow_keep_port" in file.read_text("utf-8")
    assert not (maya / "2026" / "scripts" / "userSetup.py").exists()
    assert maya_startup.keep_on(home, folder=maya) == []
    # The lines of an earlier DevFlow, which opened the port only once, are brought up to date.
    old = file.read_text("utf-8").replace("timer.start(5000)", "pass")
    file.write_text("import mine\n" + old, encoding="utf-8")
    assert maya_startup.keep_on(home, folder=maya) == ["2027"]
    now = file.read_text("utf-8")
    assert "import mine" in now and "timer.start(5000)" in now
    maya_startup.remember(home, "2026", True)
    assert maya_startup.keep_on(home, folder=maya) == ["2026"]


def test_a_port_on_its_way_is_waited_for(monkeypatch: pytest.MonkeyPatch) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setattr(maya_port, "programs", lambda: [Program(5, 1, "maya.exe")])
    server = socket.socket()

    def open_later() -> None:
        time.sleep(0.6)
        server.bind(("127.0.0.1", port))
        server.listen()

    late = threading.Thread(target=open_later)
    late.start()
    try:
        maya_port._connect(port).close()
        late.join()
    finally:
        server.close()
    monkeypatch.setattr(maya_port, "programs", lambda: [])
    began = time.monotonic()
    with pytest.raises(OSError):
        maya_port._connect(port)
    assert time.monotonic() - began < 8  # Maya is closed: no use in waiting


def test_maya_is_found_whatever_port_was_typed_and_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real case: 27211, where Maya's own MCP server listens, was typed as DevFlow's port, and
    7002 was taken too. Maya's start file finds a free one and DevFlow finds Maya."""
    maya = tmp_path / "maya"
    (maya / "2027").mkdir(parents=True)
    monkeypatch.setenv("MAYA_APP_DIR", str(maya))
    monkeypatch.setattr(maya_port, "CONNECT_PATIENCE", 0)
    monkeypatch.setattr(maya_port, "programs", lambda: [Program(os.getpid(), 1, "maya.exe")])

    class Mcp(BaseHTTPRequestHandler):
        def log_message(self, *_: Any) -> None: ...

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        first = min(probe.getsockname()[1], 65000)
    monkeypatch.setattr(maya_port, "DEFAULT_PORT", first)  # in the place of 7002
    monkeypatch.setattr(maya_startup, "PORTS", range(first, first + 10))
    taken = []
    for port in (first, 27211):
        with contextlib.suppress(OSError):  # taken on this computer already: just as good
            taken.append(ThreadingHTTPServer(("127.0.0.1", port), Mcp))
            threading.Thread(target=taken[-1].serve_forever, daemon=True).start()
    opened: list[FakeMaya] = []

    def command_port(asked: str = "", name: str = "", **_: Any) -> bool:
        if name:
            try:
                opened.append(FakeMaya(port=int(name.rpartition(":")[2])))
            except OSError as exc:
                raise RuntimeError("Socket Error: No command port created. (10048)") from exc
        return False

    try:
        assert not maya_port.answers(27211)  # something accepts there, and it is not Maya
        script = maya_startup.set_startup("2027", True, folder=maya)[0].file.read_text("utf-8")
        cmds: Any = types.ModuleType("maya.cmds")
        cmds.commandPort = command_port
        for name in ("maya", "maya.utils"):
            monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
        monkeypatch.setitem(sys.modules, "maya.cmds", cmds)
        sys.modules["maya"].cmds = cmds  # type: ignore[attr-defined]
        later: list[Any] = []
        sys.modules["maya.utils"].executeDeferred = later.append  # type: ignore[attr-defined]
        sys.modules["maya"].utils = sys.modules["maya.utils"]  # type: ignore[attr-defined]
        scope: dict[str, Any] = {}
        exec(compile(script, "userSetup.py", "exec"), scope)
        scope["_devflow_open_port"]()
        assert len(later) == 1 and first < opened[0].port < first + 10
        assert maya_port.answers(27211)
        assert maya_port.run("result = 6 * 7", port=27211)["result"] == 42
        assert port_of({"args": ["mcp-server", "maya", "--port", "27211"]}) == 7002
        # A Maya that is gone is not looked for.
        monkeypatch.setattr(maya_port, "programs", lambda: [Program(1, 1, "explorer.exe")])
        assert maya_port.announced() == []
    finally:
        for one in opened:
            one.close()
        for server in taken:
            server.shutdown()
            server.server_close()


def test_the_page_is_told(ctx: AppContext) -> None:
    from fastapi.testclient import TestClient

    from devflow.web.app import CLIENT_HEADER, create_app

    app = create_app(ctx, allowed_hosts={"testserver"}, keep_connected=False)
    with TestClient(app, headers={CLIENT_HEADER: "test"}) as page:
        assert page.get("/api/programs").json() == {"studio": OFF, "maya": OFF}


assert ROBLOX.health_tool == studio_proxy.LIST
