"""The installed DevFlow with the real Claude Code and a stand-in for its service.

It talks to the program as its page does. ``python packaging/test_installed.py PART FOLDER
PROGRAM...``, where PROGRAM is DevFlow.exe, and PART is one of:

work    two applications, two requests in a row (one asks for Maya), a stop while Claude works
stuck   a request whose copy of the files never ends; then the program is ended
after   the same folder, perhaps with a newer program: what was left can be stopped, and
        the conversation goes on
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_real_claude import CONSOLE_PYTHON, KEY, SERVER, Service, endless_copy, say

PORT = 8822
CONFIG = """[claude_cli]
billing_mode = "api_key"
check_updates = false
[skills]
suggest = false
[mobile]
enabled = false
"""


def call(path: str, body: Any = None, method: str | None = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/api{path}",
        data=data,
        method=method or ("GET" if data is None else "POST"),
        headers={"X-DevFlow-Client": "test", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{path}: {exc.code} {exc.read()[:500]!r}") from exc


def wait(what: str, check: Callable[[], object], limit: float) -> float:
    begun = time.monotonic()
    while not check():
        if time.monotonic() - begun > limit:
            raise SystemExit(f"NOT IN TIME after {limit:.0f} s: {what}")
        time.sleep(0.3)
    took = time.monotonic() - begun
    say(f"{what}: after {took:.1f} s")
    return took


class Installed:
    def __init__(self, folder: Path, command: list[str]) -> None:
        self.folder, self.home = folder, folder / "home"
        self.home.mkdir(parents=True, exist_ok=True)
        config = self.home / "config.toml"
        if not config.exists():
            config.write_text(CONFIG, encoding="utf-8")
        service = ThreadingHTTPServer(("127.0.0.1", 0), Service)
        service.daemon_threads = True
        threading.Thread(target=service.serve_forever, daemon=True).start()
        env = {
            **os.environ,
            "CLAUDE_CONFIG_DIR": str(folder / "user"),
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{service.server_port}",
            "ANTHROPIC_API_KEY": KEY,
            "DEVFLOW_NO_WINDOW": "1",
        }
        self.process = subprocess.Popen(
            [*command, "--home", str(self.home), "--port", str(PORT)], env=env
        )
        wait("the program answers", self.answers, 90)
        say("version", call("/status").get("version"))

    def answers(self) -> bool:
        try:
            return bool(call("/status"))
        except (OSError, RuntimeError):
            return False

    def end(self) -> None:
        """As the task manager does; nothing gets to tidy up."""
        self.process.kill()
        self.process.wait(30)
        wait("the program is gone", lambda: not self.answers(), 30)

    def project(self, name: str) -> tuple[Path, str]:
        game = self.folder / name
        game.mkdir(parents=True)
        (game / "init.server.lua").write_text("print('hi')\n", encoding="utf-8")
        call("/projects", {"name": name, "path": str(game)})
        return game, call("/conversations", {"project": name})["id"]

    def application(self, game: Path, project: str, name: str) -> None:
        script = self.home / f"{name}.py"
        script.write_text(SERVER, encoding="utf-8")
        path = game / ".mcp.json"
        known = json.loads(path.read_text()) if path.exists() else {"mcpServers": {}}
        known["mcpServers"][name] = {"command": CONSOLE_PYTHON, "args": [str(script)]}
        path.write_text(json.dumps(known))
        call(f"/projects/{project}/capabilities/scan", {})
        for cap in call(f"/capabilities?project={project}"):
            if cap["name"] == name:
                call(f"/capabilities/{cap['id']}/approve", {})

    def send(self, conversation: str, text: str, **more: Any) -> str:
        sent = call(f"/conversations/{conversation}/messages", {"text": text, **more})
        return str(sent["task"]["id"])

    def events(self, task: str) -> list[dict[str, Any]]:
        return list(call(f"/events?task_id={task}&after=0"))

    def has(self, task: str, kind: str) -> bool:
        return any(e["kind"] == kind for e in self.events(task))

    def state(self, task: str) -> str:
        changes = [e for e in self.events(task) if e["kind"] == "task.state_changed"]
        return str(changes[-1]["payload"]["to"]) if changes else "received"

    def finish(self, task: str, wanted: str, limit: float) -> float:
        ended = {"completed", "failed", "cancelled"}
        took = wait("the end of the work", lambda: self.state(task) in ended, limit)
        for event in self.events(task):
            say("  ", event["kind"], json.dumps(event["payload"])[:140])
        if self.state(task) != wanted:
            raise SystemExit(f"it ended {self.state(task)}, not {wanted}")
        return took


def asked(task: str) -> list[str]:
    return [a["id"] for a in call("/approvals") if a["task_id"] == task]


def work(app: Installed) -> None:
    game, conversation = app.project("game")
    app.application(game, "game", "roblox-studio")
    app.application(game, "game", "maya")
    app.finish(app.send(conversation, "sistema la testa del capybara"), "completed", 90)
    second = app.send(conversation, "migliora tutte le creature")
    # 3D models need Maya, and DevFlow's own way into it is not connected: it asks first.
    wait("the question about Maya", lambda: asked(second), 60)
    if app.has(second, "runtime.started"):
        raise SystemExit("the work did not wait for the answer")
    call(f"/approvals/{asked(second)[0]}/decision", {"approve": False})
    app.finish(second, "completed", 90)
    started = next(e["payload"] for e in app.events(second) if e["kind"] == "runtime.started")
    say("servers", started["mcp_servers"])
    third = app.send(conversation, "correggi lo script del server")
    # After DevFlow's own small call, which has to be answered.
    wait("the work is prepared", lambda: app.has(third, "task.plan"), 60)
    Service.slow.set()
    wait("Claude works", lambda: app.has(third, "runtime.started"), 60)
    call(f"/tasks/{third}/cancel", {})
    if app.finish(third, "cancelled", 40) > 15:
        raise SystemExit("the stop took too long")
    Service.slow.clear()


def stuck(app: Installed) -> None:
    game, conversation = app.project("stuck")
    endless_copy(game, app.home)
    task = app.send(conversation, "sistema la testa del capybara")
    wait("the work begins", lambda: app.has(task, "session.started"), 60)
    time.sleep(5)
    if app.state(task) != "executing":
        raise SystemExit(f"it is {app.state(task)}")
    (app.folder / "left.json").write_text(json.dumps([conversation, task]))


def after(app: Installed) -> None:
    conversation, task = json.loads((app.folder / "left.json").read_text())
    shown = call(f"/conversations/{conversation}")
    say("left:", shown["active_task"]["state"], shown["active_task_interrupted"])
    if not shown["active_task_interrupted"]:
        raise SystemExit("it is not shown as interrupted")
    if call(f"/tasks/{task}/cancel", {})["cancel"] != "done":
        raise SystemExit("it could not be stopped")
    # The copy still never ends: a stop works at once ...
    again = app.send(conversation, "riprova")
    wait("the page says that it copies", lambda: app.has(again, "workspace.copying"), 60)
    call(f"/conversations/{conversation}/messages", {"text": "continua il lavoro", "live": True})
    call(f"/tasks/{again}/cancel", {})
    if app.finish(again, "cancelled", 40) > 10 or app.has(again, "runtime.process"):
        raise SystemExit("the stop did not work")
    # ... and without one the work goes on after a minute. The live message waits in the queue.
    queued = call(f"/conversations/{conversation}")["queued_task_ids"]
    if len(queued) != 1:
        raise SystemExit(f"queue: {queued}")
    call(f"/conversations/{conversation}/queue/run", {})
    app.finish(queued[0], "completed", 150)


def main() -> int:
    part, folder, command = sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3:]
    app = Installed(folder, command)
    try:
        {"work": work, "stuck": stuck, "after": after}[part](app)
    finally:
        app.end()
    say(f"== {part}: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
