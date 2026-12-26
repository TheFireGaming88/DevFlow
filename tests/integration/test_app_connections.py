"""Connecting Roblox Studio and Maya to a project, against stand-ins for both."""

from __future__ import annotations

import io
import json
import math
import re
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.capabilities import apps
from devflow.capabilities.apps import parse_entry, prepare
from devflow.config import secrets as secrets_module
from devflow.domain.enums import ApprovalState
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.mcp.client import probe
from devflow.mcp.maya_port import MayaError
from devflow.mcp.maya_port import run as run_in_maya
from devflow.mcp.maya_server import MayaTools
from devflow.mcp.server import Toolset, serve
from devflow.policy.inline import InlineApprovals
from devflow.skills.service import GUIDES
from tests.fakes.fake_maya import FakeMaya
from tests.integration.test_cli_runtimes import run

FAKE_MCP = Path(__file__).resolve().parent.parent / "fakes" / "fake_mcp.py"
TOKEN = "jX7DI_TeWCfy6T8l76LVARpx"


@pytest.fixture(autouse=True)
def _no_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    # Never write into the developer's real credential store.
    monkeypatch.setattr(secrets_module, "_keyring", lambda: None)


@pytest.fixture
def ctx(home: Path) -> AppContext:
    return initialize(home)[0]


@pytest.fixture
def project(ctx: AppContext, tmp_path: Path) -> Path:
    root = tmp_path / "game"
    root.mkdir()
    ctx.projects_add(root) if hasattr(ctx, "projects_add") else _add_project(ctx, root)
    return root


def _add_project(ctx: AppContext, root: Path) -> None:
    from devflow.storage.repositories import projects as projects_repo

    with ctx.db.transaction() as conn:
        projects_repo.create(conn, "game", root_path=str(root))


@pytest.fixture
def maya() -> Iterator[FakeMaya]:
    fake = FakeMaya()
    yield fake
    fake.close()


def fake_studio(mode: str = "ok") -> dict[str, Any]:
    return {"command": sys.executable, "args": [str(FAKE_MCP), mode]}


# --- the client ----------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["ok", "noisy"])
def test_a_stdio_server_is_probed(mode: str) -> None:
    result = probe(fake_studio(mode), health_tool="list_roblox_studios")
    assert result.ok, result.error
    assert (result.server_name, result.server_version) == ("fake-studio", "1.2")
    assert [t.name for t in result.tools] == [
        "list_roblox_studios",
        "script_read",
        "screen_capture",
        "execute_luau",
    ]
    assert [t.read_only for t in result.tools] == [None, True, False, False]
    assert result.call_text == "Place1 (id 7)"


def test_a_server_that_does_not_work_says_why() -> None:
    crashed = probe(fake_studio("crash"))
    assert not crashed.ok and "Studio is not installed" in str(crashed.error)
    started = time.monotonic()
    silent = probe(fake_studio("silent"), timeout=1)
    assert not silent.ok and "no answer to initialize" in str(silent.error)
    assert time.monotonic() - started < 10  # the program was stopped, not waited for
    missing = probe({"command": "no-such-program-here"})
    assert "was not found" in str(missing.error)
    assert "neither a command nor a url" in str(probe({}).error)


class _HttpMcp(BaseHTTPRequestHandler):
    """Answers like Maya's server: a bearer token, a session id, JSON or an event stream."""

    seen: list[tuple[str, str | None]] = []

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append((body["method"], self.headers.get("Mcp-Session-Id")))
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            self.send_response(401)
            self.end_headers()
            return
        if "id" not in body:
            self.send_response(202)
            self.end_headers()
            return
        if body["method"] == "initialize":
            result: dict[str, Any] = {
                "protocolVersion": "2025-06-18",
                "serverInfo": {"name": "maya", "version": "2027.3"},
            }
        else:
            result = {"tools": [{"name": "get_scene", "annotations": {"readOnlyHint": True}}]}
        answer = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
        stream = body["method"] == "tools/list"
        data = f"event: message\ndata: {answer}\n\n" if stream else answer
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
        self.send_header("Mcp-Session-Id", "s-1")
        self.end_headers()
        self.wfile.write(data.encode())

    def do_DELETE(self) -> None:
        self.seen.append(("DELETE", self.headers.get("Mcp-Session-Id")))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def maya_http() -> Iterator[str]:
    _HttpMcp.seen = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HttpMcp)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/mcp"
    server.shutdown()


def copied_entry(url: str, token: str = TOKEN) -> str:
    """The text of Maya's Copy button, as its help page shows it (no outer braces)."""
    return (
        f'"mayamcp-27210": {{\n  "url": "{url}",\n  "type": "http",\n  "headers": {{\n'
        f'    "Authorization": "Bearer {token}"\n  }}\n}}'
    )


def test_an_http_server_is_probed(maya_http: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")  # never used for this computer
    headers = {"Authorization": "Bearer ${MAYA_TOKEN}"}
    definition = {"type": "http", "url": maya_http, "headers": headers}
    result = probe(definition, env={"MAYA_TOKEN": TOKEN})
    assert result.ok, result.error
    assert [(t.name, t.read_only) for t in result.tools] == [("get_scene", True)]
    assert _HttpMcp.seen == [
        ("initialize", None),
        ("notifications/initialized", "s-1"),
        ("tools/list", "s-1"),
        ("DELETE", "s-1"),
    ]
    refused = probe(definition, env={"MAYA_TOKEN": "old"})
    assert "refused the token (HTTP 401)" in str(refused.error)
    closed = probe({"type": "http", "url": "http://127.0.0.1:9/mcp"})
    assert "nothing answers at" in str(closed.error)


# --- connecting ------------------------------------------------------------------------


def test_the_entry_copied_in_maya_is_read() -> None:
    url = "http://127.0.0.1:27210/mcp"
    entry = copied_entry(url)
    whole = f'{{"mcpServers": {{{entry}}}}}'
    for text in (entry, entry + ",", "{" + entry + "}", whole):
        assert parse_entry(text) == (url, TOKEN)
    for bad in (
        "nonsense",
        copied_entry("http://example.com/mcp"),
        '{"x": {"url": "' + url + '"}}',
    ):
        with pytest.raises(ValidationError):
            parse_entry(bad)


def test_connecting_maya_keeps_the_token_out_of_the_project(
    ctx: AppContext, project: Path, maya_http: str
) -> None:
    (project / ".mcp.json").write_text('{"mcpServers": {"mine": {"command": "x"}}, "keep": 1}')
    done = ctx.capabilities.connect_app("game", "maya", entry=copied_entry(maya_http))
    assert done.change == "added" and done.probe is not None and done.probe.ok
    written = (project / ".mcp.json").read_text()
    assert TOKEN not in written and "${DEVFLOW_SECRET_MAYA}" in written
    data = json.loads(written)
    assert data["keep"] == 1 and data["mcpServers"]["mine"] == {"command": "x"}
    assert done.capability.enabled and done.capability.tool_policy == "all"
    assert TOKEN.encode() not in ctx.db.path.read_bytes()

    enabled = ctx.capabilities.enabled_servers(done.capability.project_id)
    launch = ctx.capabilities.for_launch(
        enabled, project_id=done.capability.project_id, task_id="task_1"
    )
    assert launch.servers["maya"]["headers"] == {"Authorization": f"Bearer {TOKEN}"}
    assert launch.allowed == ["mcp__maya__*"]
    assert any(
        "do not work from here" in " ".join(g.split()) or "not work" in g for g in launch.guidance
    )

    # A new token after a Maya restart changes nothing in the project.
    again = ctx.capabilities.connect_app(
        "game", "maya", entry=copied_entry(maya_http, "fresh-token-1")
    )
    assert again.change == "unchanged" and again.probe is not None and not again.probe.ok
    assert (project / ".mcp.json").read_text() == written

    ctx.capabilities.secrets.path.unlink()
    launch = ctx.capabilities.for_launch(
        enabled, project_id=done.capability.project_id, task_id="task_1"
    )
    assert launch.servers == {} and "devflow connect maya" in launch.notes[-1]


def test_roblox_studio_uses_the_documented_commands(ctx: AppContext) -> None:
    secrets = ctx.capabilities.secrets
    windows = prepare(apps.ROBLOX, secrets=secrets, platform="win32").definition
    assert windows == {"command": "cmd.exe", "args": ["/c", "%LOCALAPPDATA%\\Roblox\\mcp.bat"]}
    mac = prepare(apps.ROBLOX, secrets=secrets, platform="darwin").definition
    assert mac == {"command": "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP"}
    with pytest.raises(ValidationError, match="operating system"):
        prepare(apps.ROBLOX, secrets=secrets, platform="linux")


def test_studio_without_an_open_place_is_not_called_connected(
    ctx: AppContext, project: Path
) -> None:
    _studio(ctx, project, "nothing-open")
    cap = ctx.capabilities.list_capabilities()[0]
    result = ctx.capabilities.test(cap.id)
    assert result.ok and not result.ready and "open Studio" in str(result.call_text)
    _studio(ctx, project, "ok")
    assert ctx.capabilities.test(cap.id).ready


def _studio(ctx: AppContext, project: Path, mode: str) -> None:
    servers = {"mcpServers": {"Roblox_Studio": fake_studio(mode)}}
    (project / ".mcp.json").write_text(json.dumps(servers), encoding="utf-8")
    ctx.capabilities.scan("game")
    ctx.capabilities.approve(ctx.capabilities.list_capabilities()[0].id)


@pytest.mark.parametrize(
    ("said", "open_"),
    [
        ("[]", False),
        ("", False),
        ('{"studios": []}', False),
        ('{"studios": [{"id": 1}]}', True),
        ('{"count": 0}', True),
        ("Studio 1: Obby", True),
        ("[1]", True),
    ],
)
def test_only_an_empty_list_means_no_studio(said: str, open_: bool) -> None:
    assert (apps.nothing_open(apps.ROBLOX, said) is None) is open_
    assert apps.nothing_open(apps.MAYA_SCRIPTS, said) is None


def test_a_missing_studio_launcher_is_explained(tmp_path: Path) -> None:
    local = tmp_path / "AppData" / "Local"
    told = apps.roblox_missing(dict(apps.ROBLOX_WINDOWS), str(local))
    assert told and "Enable Studio as MCP server" in told
    (local / "Roblox").mkdir(parents=True)
    (local / "Roblox" / "mcp.bat").write_text("@echo off", encoding="utf-8")
    assert apps.roblox_missing(dict(apps.ROBLOX_WINDOWS), str(local)) is None
    assert apps.roblox_missing({"command": "other"}, str(tmp_path / "none")) is None


def test_a_waiting_maya_points_to_its_dialog(
    ctx: AppContext, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Maya holds its answer until the user accepts the connection in a dialog."""
    from dataclasses import replace

    class Waiting(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            time.sleep(3)

        def log_message(self, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Waiting)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    assert apps.MAYA.timeout == 60
    monkeypatch.setitem(apps.BY_SERVER, "maya", replace(apps.MAYA, timeout=0.5))
    done = ctx.capabilities.connect_app(
        "game", "maya", entry=copied_entry(f"http://127.0.0.1:{server.server_port}/mcp")
    )
    server.shutdown()
    assert done.probe and not done.probe.ok and "click OK" in str(done.probe.error)


def test_studio_tools_follow_the_policy(
    ctx: AppContext, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepared = apps.Prepared(fake_studio())
    monkeypatch.setattr("devflow.capabilities.service.prepare", lambda *a, **k: prepared)
    done = ctx.capabilities.connect_app("game", "roblox-studio")
    cap = done.capability
    assert done.probe is not None and done.probe.call_text == "Place1 (id 7)"
    assert cap.tool_policy == "read"

    def rules() -> tuple[list[str], list[str]]:
        enabled = ctx.capabilities.enabled_servers(cap.project_id)
        launch = ctx.capabilities.for_launch(enabled, project_id=cap.project_id, task_id="t")
        return launch.allowed, launch.denied

    allowed, denied = rules()
    assert "mcp__Roblox_Studio__script_read" in allowed
    assert "mcp__Roblox_Studio__list_roblox_studios" in allowed  # known to only read
    assert "mcp__Roblox_Studio__screen_capture" not in allowed  # the server says it writes
    assert "mcp__Roblox_Studio__execute_luau" not in allowed
    assert denied == ["mcp__Roblox_Studio__submit_feedback"]
    ctx.capabilities.set_tool_policy(cap.id, "all")
    assert rules()[0] == ["mcp__Roblox_Studio__*"]
    ctx.capabilities.set_tool_policy(cap.id, "ask")
    assert rules()[0] == []
    with pytest.raises(ValidationError):
        ctx.capabilities.set_tool_policy(cap.id, "everything")

    # Someone's own entry of the same name is not overwritten unasked.
    apps.write_server(project, "Roblox_Studio", {"command": "other"}, replace=True)
    with pytest.raises(ValidationError, match="--replace"):
        ctx.capabilities.connect_app("game", "roblox-studio")
    with pytest.raises(InvalidTransitionError, match="not approved as it is defined now"):
        ctx.capabilities.test(cap.id)


def test_connect_from_the_command_line(
    ctx: AppContext,
    project: Path,
    home: Path,
    tmp_path: Path,
    maya_http: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    base = ("--home", str(home))
    code, out, _ = run(capsys, *base, "connect")
    assert code == 0 and "Enable Studio as MCP server" in out and "commandPort" in out
    entry = tmp_path / "entry.txt"
    entry.write_text(copied_entry(maya_http), encoding="utf-8-sig")  # as Notepad may save it
    options = ("--project", "game", "--entry-file", str(entry))
    code, out, _ = run(capsys, *base, "connect", "maya", *options)
    assert code == 0 and "connected to maya 2027.3, 1 tool(s)" in out
    assert TOKEN not in out
    [cap] = ctx.capabilities.list_capabilities()
    code, out, _ = run(capsys, *base, "capability", "test", cap.id)
    assert code == 0 and "get_scene" in out
    code, out, _ = run(capsys, *base, "capability", "policy", cap.id, "ask")
    assert code == 0 and "needs your approval" in out
    code, out, _ = run(
        capsys, *base, "connect", "maya-scripts", "--project", "game", "--port", "9999"
    )
    assert code == 1 and "maya_status" not in out and "nothing listens on 127.0.0.1:9999" in out


# --- Maya's command port ----------------------------------------------------------------


def test_a_script_runs_in_maya_as_one_undo_step(maya: FakeMaya) -> None:
    code = "print('making it')\nresult = cmds.polySphere(name='ball')\n# " + "x" * 9000
    answer = run_in_maya(code, port=maya.port)
    assert answer == {"ok": True, "result": ["ball", "polySphere1"], "stdout": "making it\n"}
    names = [c[0] for c in maya.calls]
    assert names == ["undoInfo", "polySphere", "undoInfo"]
    failed = run_in_maya("cmds.polyCube()\nraise ValueError('bad bevel')", port=maya.port)
    assert not failed["ok"] and "bad bevel" in failed["error"] and "line 2" in failed["error"]
    assert maya.calls[-1][0] == "undoInfo" and maya.calls[-1][2] == {"closeChunk": True}
    run_in_maya("polyCube", language="mel", port=maya.port)
    assert ("mel.eval", ("polyCube",), {}) in maya.calls


def test_a_port_that_cannot_run_python_is_explained() -> None:
    with pytest.raises(MayaError, match="commandPort"):
        run_in_maya("pass", port=9)
    mel = FakeMaya(mel_port=True)
    try:
        with pytest.raises(MayaError, match="Syntax error"):
            run_in_maya("pass", port=mel.port)
    finally:
        mel.close()


class _Client:
    """Talks to the server over in-memory pipes, as Claude Code does over stdio."""

    def __init__(self, tools: Toolset) -> None:
        import os

        read_in, self._write = os.pipe()
        read_out, write_out = os.pipe()
        self.received: dict[Any, dict[str, Any]] = {}
        self.stdin = os.fdopen(self._write, "wb")
        self.stdout = os.fdopen(read_out, "rb")
        source, sink = os.fdopen(read_in, "rb"), os.fdopen(write_out, "wb")
        self.thread = threading.Thread(target=serve, args=(tools, source, sink), daemon=True)
        self.thread.start()

    def send(self, method: str, params: dict[str, Any], request_id: int | None = None) -> None:
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            message["id"] = request_id
        self.stdin.write(json.dumps(message).encode() + b"\n")
        self.stdin.flush()

    def answer(self, request_id: int) -> dict[str, Any]:
        # Answers may come in another order than the calls.
        while request_id not in self.received:
            message = json.loads(self.stdout.readline())
            self.received[message.get("id")] = dict(message)
        return self.received.pop(request_id)

    def call(self, request_id: int, name: str, **arguments: Any) -> None:
        self.send("tools/call", {"name": name, "arguments": arguments}, request_id)


def _pending(ctx: AppContext) -> Any:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        items = ctx.approvals.list_approvals(state=ApprovalState.PENDING)
        if items:
            return items[0]
        time.sleep(0.02)
    raise AssertionError("no approval was requested")


def test_the_maya_server_runs_a_script_only_after_approval(ctx: AppContext, maya: FakeMaya) -> None:
    task = ctx.tasks.submit("model a ball")
    client = _Client(
        MayaTools(
            InlineApprovals(ctx.approvals, task_id=task.id, poll_seconds=0.02), port=maya.port
        )
    )
    client.send("initialize", {"protocolVersion": "2025-06-18"}, 1)
    hello = client.answer(1)["result"]
    assert hello["protocolVersion"] == "2025-06-18" and "approval" in hello["instructions"]
    client.send("tools/list", {}, 2)
    tools = {t["name"]: t for t in client.answer(2)["result"]["tools"]}
    assert tools["maya_run_script"]["annotations"]["readOnlyHint"] is False

    client.call(3, "maya_status")
    status = json.loads(client.answer(3)["result"]["content"][0]["text"])
    assert status["maya_version"] == "2027" and status["scene"] == "C:/scenes/car.mb"

    code = "result = cmds.polySphere(name='ball')"
    client.call(4, "maya_run_script", purpose="Add a ball", code=code)
    approval = _pending(ctx)
    assert approval.task_id == task.id and code in approval.description
    assert "polySphere" not in [c[0] for c in maya.calls]  # nothing ran yet
    ctx.approvals.decide(approval.id, approve=True)
    done = client.answer(4)["result"]
    assert not done["isError"] and '"ball"' in done["content"][0]["text"]

    client.call(5, "maya_run_script", purpose="Delete all", code="cmds.delete(all=True)")
    ctx.approvals.decide(_pending(ctx).id, approve=False, note="keep the scene")
    refused = client.answer(5)["result"]
    assert refused["isError"] and "keep the scene" in refused["content"][0]["text"]
    assert "delete" not in [c[0] for c in maya.calls]

    client.call(6, "maya_scene")
    scene = json.loads(client.answer(6)["result"]["content"][0]["text"])
    assert scene["objects"][0]["mesh"]["triangle"] == 12
    client.call(7, "maya_capture")
    image = client.answer(7)["result"]["content"][0]
    assert image["mimeType"] == "image/png" and image["data"]
    client.send("nothing/like/this", {}, 8)
    assert client.answer(8)["error"]["code"] == -32601

    # The client goes away while a script waits: the request is withdrawn.
    client.call(9, "maya_run_script", purpose="Late", code="cmds.polyCube()")
    late = _pending(ctx)
    client.stdin.close()
    client.thread.join(5)
    assert ctx.approvals.get(late.id).state == ApprovalState.EXPIRED
    assert "polyCube" not in [c[0] for c in maya.calls]


def test_waiting_ends_and_policy_all_does_not_ask(ctx: AppContext, maya: FakeMaya) -> None:
    said: list[str] = []
    slow = MayaTools(InlineApprovals(ctx.approvals, wait=0.05, poll_seconds=0.01), port=maya.port)
    args = {"purpose": "p", "code": "cmds.polyCube()"}
    answer = slow.call("maya_run_script", args, threading.Event(), said.append)
    assert answer["isError"] and "nobody answered" in answer["content"][0]["text"]
    assert ctx.approvals.list_approvals(state=ApprovalState.PENDING) == []
    free = MayaTools(InlineApprovals(ctx.approvals), port=maya.port, ask=False)
    answer = free.call("maya_run_script", args, threading.Event(), said.append)
    assert not answer["isError"] and maya.calls[-2][0] == "polyCube"
    out = io.BytesIO()
    serve(free, io.BytesIO(b"not json\n"), out)
    assert json.loads(out.getvalue())["error"]["code"] == -32700


def test_a_run_that_ends_withdraws_its_waiting_script(ctx: AppContext) -> None:
    from devflow.domain.enums import ActionCategory

    task = ctx.tasks.submit("t")
    ask = {"category": ActionCategory.EXECUTE_UNTRUSTED_CODE, "target": "Maya", "task_id": task.id}
    inline = ctx.approvals.request(
        **ask, description="s", resolution_hint={"inline": "x"}, pause_task=False
    )
    other = ctx.approvals.request(**ask, description="s", pause_task=False)
    assert ctx.approvals.expire_inline(task.id) == 1
    assert ctx.approvals.get(inline.id).state == ApprovalState.EXPIRED
    assert ctx.approvals.get(other.id).state == ApprovalState.PENDING


def test_maya_shows_a_model_from_several_sides_and_leaves_the_view_alone(
    ctx: AppContext, maya: FakeMaya
) -> None:
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port)
    maya.nodes = ["|knight"]
    maya.view.update({"displayAppearance": "wireframe", "displayLights": "all"})
    before = dict(maya.view)
    done = tools.call("maya_views", {"style": "clay"}, threading.Event(), lambda _: None)
    kinds = [c["type"] for c in done["content"]]
    assert not done["isError"] and kinds == ["image"] * 4 + ["text"]
    assert "three_quarter, front, left, three_quarter_back" in done["content"][-1]["text"]
    shots = [k for n, _, k in maya.calls if n == "playblast"]
    assert all(k["editorPanelName"] == "modelPanel4" for k in shots)
    assert all(s % 4 == 0 for k in shots for s in k["widthHeight"])
    assert {k: maya.view[k] for k in before} == before
    assert ("delete", ("devflow_view",), {}) in maya.calls
    undo = [k for n, _, k in maya.calls if n == "undoInfo" and "stateWithoutFlush" in k]
    assert undo == [{"stateWithoutFlush": False}, {"stateWithoutFlush": True}]
    # Nothing was changed before, so Maya must not ask to save when it closes.
    assert ("file", (), {"modified": False}) in maya.calls
    # Every corner of the 2 x 4 x 2 box lies inside the picture of the front camera.
    away = [a[3] for n, a, _ in maya.calls if n == "setAttr" and a[0] == "camera1.translate"]
    assert 2 / math.tan(math.radians(39.6) / 2) < away[1] - 1 < 7

    wrong = tools.call("maya_views", {"views": ["inside"]}, threading.Event(), lambda _: None)
    assert wrong["isError"] and "three_quarter" in wrong["content"][0]["text"]
    gone = tools.call("maya_views", {"objects": ["horse"]}, threading.Event(), lambda _: None)
    assert gone["isError"] and "not in the scene: horse" in gone["content"][0]["text"]


def test_maya_hands_over_a_mesh_and_devflow_judges_it(ctx: AppContext, maya: FakeMaya) -> None:
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port)
    maya.nodes = ["|pCube1"]
    maya.mesh = {
        "points": [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]],
        "faces": [[0, 1, 2, 3]],
        "uvs": [],
    }
    done = tools.call("maya_check", {}, threading.Event(), lambda _: None)
    said = done["content"][0]["text"]
    assert not done["isError"], said
    assert "1 hole (4 open edges)" in said and "no UVs" in said
    assert "construction history left (1 node)" in said and "no material of its own" in said
    assert ctx.approvals.list_approvals() == []  # looking needs nobody's permission


def test_a_script_makes_a_body_with_the_shapes(ctx: AppContext, maya: FakeMaya) -> None:
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port, ask=False)
    code = (
        "fur = shapes.material('fur', (0.5, 0.3, 0.2), roughness=0.8)\n"
        "body = shapes.skin('body', [{'at': (0, 1, 0), 'radius': 1.0}], detail=12, "
        "at=(0, 2, 0), material=fur)\n"
        "shapes.push(body, (0, 4, 0), 0.6, move=(0, 0.2, 0))\n"
        "result = shapes.finish(body, group='creature')\n"
    )
    done = tools.call(
        "maya_run_script", {"purpose": "body", "code": code}, threading.Event(), lambda _: None
    )
    assert not done["isError"], done["content"][0]["text"]
    assert 'result: ["creature"]' in done["content"][0]["text"]
    heights = [p[1] for p in maya.mesh["points"]]
    assert 1.95 < min(heights) < 2.05 and 3.95 < max(heights) < 4.05
    named = [n for n, _, _ in maya.calls]
    # Maya's own mesh class cannot be undone: the object that stays comes from `duplicate`.
    assert named.index("duplicate") < named.index("delete") < named.index("polySoftEdge")
    assert ("sets", ("body",), {"edit": True, "forceElement": "furSG"}) in maya.calls
    assert any(n == "xform" and ".vtx[" in a[0] for n, a, _ in maya.calls)
    switched = [k["stateWithoutFlush"] for n, _, k in maya.calls if "stateWithoutFlush" in k]
    assert switched == [False, True, False, True]


def test_a_script_of_the_project_runs_from_its_file(
    ctx: AppContext, maya: FakeMaya, tmp_path: Path
) -> None:
    project = tmp_path / "game"
    (project / "models").mkdir(parents=True)
    (project / "models" / "rex.py").write_text("result = [FOLDER, bool(shapes.skin)]", "utf-8")
    (tmp_path / "outside.py").write_text("result = 1", encoding="utf-8")
    (project / "notes.txt").write_text("result = 1", encoding="utf-8")
    asked: list[str] = []
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port, project=project)
    tools._wait_for_user = lambda code, *_: asked.append(code)  # type: ignore[method-assign]

    def run(**args: str) -> dict[str, Any]:
        given = {"purpose": "a rex", **args}
        return tools.call("maya_run_script", given, threading.Event(), lambda _: None)

    done = run(file="models/rex.py")
    assert done["content"][0]["text"] == f'result: ["{project.as_posix()}", true]'
    assert asked == ["result = [FOLDER, bool(shapes.skin)]"]  # the user sees what will run
    for wrong in ({"file": "../outside.py"}, {"file": "notes.txt"}, {"file": "models"}, {}):
        assert run(**wrong)["isError"]
    assert len(asked) == 1


def test_an_example_of_the_modelling_guide_runs(ctx: AppContext, maya: FakeMaya) -> None:
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port, ask=False)
    guide = (GUIDES / "devflow-3d-modeling" / "SKILL.md").read_text(encoding="utf-8")
    code = re.findall(r"```python\n(.*?)```", guide, re.DOTALL)[1]
    # Painting is tested elsewhere, on a scene that keeps its meshes.
    code = re.sub(r"names = shapes\.paint\(.*?\n", "names = ['Blade']\nprint(FOLDER)\n", code)
    done = tools.call(
        "maya_run_script", {"purpose": "a", "code": code}, threading.Event(), lambda _: None
    )
    folder = Path.cwd().as_posix()
    assert done["content"][0]["text"] == f'printed:\n{folder}\n\nresult: ["Sword"]'
    made = {k["name"] for n, _, k in maya.calls if n == "duplicate"}
    assert {"Blade", "Guard_L", "Pommel"} <= made
