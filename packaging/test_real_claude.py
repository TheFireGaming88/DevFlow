"""DevFlow with the real Claude Code and a stand-in for its service: needs no account.

The tests of the suite use a stand-in for Claude Code itself, so they cannot tell how the
real program behaves when DevFlow starts it, writes to it, listens and stops it. This does,
on each system: python packaging/test_real_claude.py WORK_FOLDER [scenario ...]
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

T0 = time.monotonic()
KEY = "sk-ant-api03-" + "stand-in" * 8  # no key of anybody: the server below takes any


def say(*what: object) -> None:
    print(f"{time.monotonic() - T0:7.1f}", *what, flush=True)


class Service(BaseHTTPRequestHandler):
    """Answers every request for a message with a few words."""

    protocol_version = "HTTP/1.1"
    asked: list[dict[str, Any]] = []
    slow = threading.Event()  # set: an answer never ends

    def log_message(self, *args: Any) -> None:
        pass

    def _json(self, value: Any) -> None:
        data = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        self._json({})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if "messages" not in body or "count_tokens" in self.path:
            self._json({"input_tokens": 10})
            return
        self.asked.append(body)
        text = "ok"
        message = {
            "id": f"msg_{len(self.asked)}",
            "type": "message",
            "role": "assistant",
            "model": body.get("model"),
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 2},
        }
        if not body.get("stream"):
            self._json(message)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        start = {**message, "content": [], "stop_reason": None}
        events = [
            {"type": "message_start", "message": start},
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text},
            },
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 2},
            },
            {"type": "message_stop"},
        ]
        try:
            for event in events:
                self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
                self.wfile.flush()
                if self.slow.is_set() and event["type"] == "content_block_start":
                    time.sleep(600)
        except OSError:
            pass
        self.close_connection = True


SERVER = """
import json, sys
silent = sys.argv[1:]
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m or "method" not in m or m["method"] in silent:
        continue
    r = {"initialize": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                        "serverInfo": {"name": "app", "version": "1"}},
         "tools/list": {"tools": [{"name": "run", "description": "x",
                                   "inputSchema": {"type": "object", "properties": {}}}]}}
    answer = {"jsonrpc": "2.0", "id": m["id"], "result": r.get(m["method"], {})}
    print(json.dumps(answer), flush=True)
"""


# pythonw has no console, like the DevFlow a user starts; its helpers need one all the same.
CONSOLE_PYTHON = sys.executable.replace("pythonw.exe", "python.exe")


class Case:
    """One DevFlow home with a project, a conversation and a request in it."""

    def __init__(self, work: Path, name: str) -> None:
        from devflow.app_context import initialize, open_app
        from devflow.chat.service import PreparedTurn
        from devflow.web.runs import RunManager
        from devflow.web.turns import Turns

        self.name = name
        self.home, self.game = work / name / "home", work / name / "game"
        self.game.mkdir(parents=True)
        (self.game / "init.server.lua").write_text("print('hi')\n")
        initialize(self.home)
        (self.home / "config.toml").write_text(
            '[claude_cli]\nbilling_mode = "api_key"\ncheck_updates = false\n'
            "[skills]\nsuggest = false\n[mobile]\nenabled = false\n"
        )
        self.ctx = open_app(self.home)
        self.runs = RunManager()
        self.runs.on_error = self.ctx.chat.could_not_run
        self.turns = Turns(self.ctx, self.runs)
        self.kind = PreparedTurn
        self.project = self._project()
        self.conversation = self.ctx.chat.create_conversation(project=self.project)

    def _project(self) -> str:
        from devflow.storage.repositories import projects as projects_repo

        with self.ctx.db.transaction() as conn:
            return projects_repo.create(conn, self.name, root_path=str(self.game)).id

    def server(self, name: str, *silent: str) -> None:
        """An application's MCP server in the project, approved."""
        script = self.home / f"{name}.py"
        script.write_text(SERVER)
        entry = {"command": CONSOLE_PYTHON, "args": [str(script), *silent]}
        if sys.platform == "win32":  # as Roblox Studio's own: a batch file starts it
            batch = self.home / f"{name}.bat"
            batch.write_text(f'@echo off\n"{CONSOLE_PYTHON}" "{script}" {" ".join(silent)}\n')
            entry = {"command": "cmd.exe", "args": ["/c", str(batch)]}
        path = self.game / ".mcp.json"
        known = json.loads(path.read_text()) if path.exists() else {"mcpServers": {}}
        known["mcpServers"][name] = entry
        path.write_text(json.dumps(known))
        self.ctx.capabilities.scan(self.project)
        for cap in self.ctx.capabilities.list_capabilities():
            if cap.name == name:
                self.ctx.capabilities.approve(cap.id)

    def send(self, text: str, **options: Any) -> str:
        turn = self.turns.send(self.conversation.id, text, runtime="claude-cli", **options)
        assert isinstance(turn, self.kind), turn
        return turn.task.id

    def events(self, task_id: str) -> list[Any]:
        return self.ctx.tasks.events(task_id)

    def follow(self, task_id: str, *, until: str | None = None, limit: float = 60) -> bool:
        """Print what happens; True when the work ended (or ``until`` happened)."""
        seen = 0
        end = time.monotonic() + limit
        while time.monotonic() < end:
            running = task_id in self.runs.active()
            for event in self.events(task_id)[seen:]:
                seen += 1
                say(f"  [{self.name}] {event.kind} {json.dumps(event.payload)[:150]}")
                if event.kind == until:
                    return True
            if not running:
                return until is None
            time.sleep(0.2)
        say(f"  [{self.name}] NOT IN TIME after {limit:.0f} s; threads:")
        frames = sys._current_frames()
        for thread in threading.enumerate():
            if thread.name.startswith("devflow") and thread.ident in frames:
                where = traceback.extract_stack(frames[thread.ident])[-4:]
                say(
                    "   ", thread.name, " <- ".join(f"{f.name}:{f.lineno}" for f in reversed(where))
                )
        return False

    def state(self, task_id: str) -> str:
        return self.ctx.tasks.get(task_id).state.value

    def stop(self, task_id: str, *, limit: float = 60) -> float:
        begun = time.monotonic()
        say(f"  [{self.name}] stop: {self.turns.cancel(task_id)}")
        self.runs.wait(task_id, limit)
        took = time.monotonic() - begun
        say(f"  [{self.name}] stopped after {took:.1f} s, state {self.state(task_id)}")
        return took


LONG = "Migliora tutte le creature: modelli, effetti, animazioni. È importante. " * 400


def plain(work: Path) -> bool:
    case = Case(work, "plain")
    task = case.send("c'è un problema: sistema la testa del capybara")
    return case.follow(task) and case.state(task) == "completed"


def servers(work: Path) -> bool:
    """A long conversation, two applications, the approval server."""
    case = Case(work, "servers")
    case.server("roblox-studio")
    case.server("maya")
    first = case.send(LONG)
    ok = case.follow(first) and case.state(first) == "completed"
    second = case.send(LONG)
    return ok and case.follow(second) and case.state(second) == "completed"


def silent(work: Path) -> bool:
    """An application that never answers."""
    case = Case(work, "silent")
    case.server("roblox-studio", "initialize")
    task = case.send("sistema la testa del capybara")
    return case.follow(task, limit=90) and case.state(task) == "completed"


def stop_early(work: Path) -> bool:
    """Stop while Claude Code still waits for an application."""
    case = Case(work, "stop_early")
    case.server("roblox-studio", "initialize")
    task = case.send("sistema la testa del capybara")
    if not case.follow(task, until="runtime.process", limit=40):
        return False
    time.sleep(3)
    return case.stop(task) < 20 and case.state(task) == "cancelled"


def stop_working(work: Path) -> bool:
    case = Case(work, "stop_working")
    case.server("roblox-studio")
    try:
        task = case.send("sistema la testa del capybara")
        ready = case.follow(task, until="task.plan", limit=40)
        Service.slow.set()  # not before: DevFlow's own small call would wait as well
        if not ready or not case.follow(task, until="runtime.started", limit=40):
            return False
        time.sleep(2)
        return case.stop(task) < 20 and case.state(task) == "cancelled"
    finally:
        Service.slow.clear()


def git_monitor(work: Path) -> bool:
    """A project in git with git's own file system monitor on."""
    case = Case(work, "git_monitor")

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(case.game), *args], check=True, stdout=subprocess.DEVNULL)

    git("init", "-q")
    git("config", "core.fsmonitor", "true")
    git("config", "core.untrackedCache", "true")
    task = case.send("sistema la testa del capybara")
    ended = case.follow(task, limit=60)
    if ended:
        subprocess.run(
            ["git", "-C", str(case.game), "fsmonitor--daemon", "stop"], check=False, timeout=20
        )
    return ended and case.state(task) == "completed"


def refused(work: Path) -> bool:
    """Auto mode is switched off: Claude Code is stopped and started again without it."""
    settings = work / "user" / "settings.json"
    settings.write_text(json.dumps({"permissions": {"disableAutoMode": "disable"}}))
    try:
        case = Case(work, "refused")
        case.server("roblox-studio")
        task = case.send("sistema la testa del capybara")
        ok = case.follow(task) and case.state(task) == "completed"
        starts = [e for e in case.events(task) if e.kind == "runtime.process"]
        return ok and len(starts) == 2
    finally:
        settings.unlink()


def endless_copy(game: Path, folder: Path) -> None:
    """The copy of the files before the work does not come to an end."""
    waits = folder / "wait.py"
    waits.write_text("import sys, time\ntime.sleep(400)\nsys.stdout.write(sys.stdin.read())\n")

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(game), *args], check=True, stdout=subprocess.DEVNULL)

    git("init", "-q")
    program = f'"{Path(CONSOLE_PYTHON).as_posix()}" "{waits.as_posix()}"'
    git("config", "filter.slow.clean", program)
    (game / ".gitattributes").write_text("*.lua filter=slow\n")


def slow_copy(work: Path) -> bool:
    """The work goes on without the copy, and Claude reads what was written meanwhile."""
    case = Case(work, "slow_copy")
    endless_copy(case.game, case.home)
    task = case.send("sistema la testa del capybara")
    if not case.follow(task, until="workspace.copying", limit=40):
        return False
    case.turns.send(case.conversation.id, "continua il lavoro", live=True)
    ended = case.follow(task, limit=120) and case.state(task) == "completed"
    return ended and any(e.kind == "runtime.message_read" for e in case.events(task))


def stuck_copy(work: Path) -> bool:
    """The user writes, then presses Stop: that has to work here as well."""
    case = Case(work, "stuck_copy")
    endless_copy(case.game, case.home)
    task = case.send("sistema la testa del capybara")
    if not case.follow(task, until="session.started", limit=40):
        return False
    time.sleep(5)
    told = case.turns.send(case.conversation.id, "continua il lavoro", live=True)
    say(f"  [stuck_copy] live message: {type(told).__name__}")
    time.sleep(5)
    took = case.stop(task, limit=330)
    case.follow(task, limit=1)
    started = any(e.kind == "runtime.process" for e in case.events(task))
    return took < 40 and case.state(task) == "cancelled" and not started


SCENARIOS = {
    s.__name__: s
    for s in (
        plain,
        servers,
        silent,
        stop_early,
        stop_working,
        git_monitor,
        refused,
        slow_copy,
        stuck_copy,
    )
}


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    names = sys.argv[2:] or list(SCENARIOS)
    if work.exists():
        raise SystemExit(f"{work} exists already")
    if sys.stdout is None:  # pythonw
        work.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = work.with_suffix(".log").open("w", encoding="utf-8", buffering=1)
    user = work / "user"
    user.mkdir(parents=True)
    service = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    service.daemon_threads = True
    threading.Thread(target=service.serve_forever, daemon=True).start()
    os.environ.update(
        CLAUDE_CONFIG_DIR=str(user),
        ANTHROPIC_BASE_URL=f"http://127.0.0.1:{service.server_port}",
        ANTHROPIC_API_KEY=KEY,
        NO_PROXY="127.0.0.1",
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
    )
    for name in list(os.environ):
        if name.startswith("CLAUDECODE") or name.startswith("CLAUDE_CODE_OAUTH"):
            del os.environ[name]
    say("claude:", shutil.which("claude"))
    results: dict[str, bool] = {}

    def run(name: str) -> None:
        try:
            results[name] = SCENARIOS[name](work)
        except Exception:
            say(name, traceback.format_exc())
            results[name] = False
        say(f"== {name}: {'ok' if results[name] else 'FAILED'}")

    for name in names:
        run(name)
    say(f"requests to the service: {len(Service.asked)}")
    sys.stdout.flush()
    os._exit(0 if all(results.values()) else 1)


if __name__ == "__main__":
    main()
