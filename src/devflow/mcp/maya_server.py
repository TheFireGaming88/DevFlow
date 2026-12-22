"""``devflow mcp-server maya``: an MCP server that lets a task work in Maya.

Autodesk's own Maya MCP server (2027.3) reads the scene for Claude Code, but its
scripting tools need an MCP client that shows MCP Apps and do not work with Claude
Code in the terminal, which is what DevFlow drives. This server fills that gap:
every script is shown in DevFlow and runs only after the user approved it there.

Reading the scene and capturing the viewport run fixed code of DevFlow's own and
need no approval.
"""

from __future__ import annotations

import base64
import hashlib
import json
import queue
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from devflow import __version__
from devflow.domain.enums import ActionCategory, ApprovalState
from devflow.errors import DevFlowError, InvalidTransitionError
from devflow.mcp import maya_port
from devflow.policy.approvals import ApprovalService

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
APPROVAL_WAIT = 20 * 60.0  # below Claude Code's 30-minute idle limit for a stdio server
PROGRESS_EVERY = 15.0
MAX_CODE = 100_000
INLINE = "inline"  # resolution_hint key: the waiting tool call acts on the decision itself

INSTRUCTIONS = (
    "Tools for the Maya session open on this computer. Look before you change: maya_status, "
    "maya_scene, maya_capture. maya_run_script shows the script to the user in DevFlow and "
    "waits for their approval, so send complete scripts with a clear purpose, not many small "
    "ones. Each script is one undo step in Maya. Set a variable named `result` to return data. "
    "Never save, overwrite or close the scene unless the user asked for it."
)

_READ = {"readOnlyHint": True, "openWorldHint": False}
_WRITE = {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "maya_status",
        "description": "Maya version, open scene, units, up axis, current frame and selection.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": _READ,
    },
    {
        "name": "maya_scene",
        "description": (
            "List transforms with their shapes, position, rotation, scale and mesh counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Name pattern, such as *wheel*"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
            },
        },
        "annotations": _READ,
    },
    {
        "name": "maya_capture",
        "description": "A PNG of the active viewport at the current frame, to check your work.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "minimum": 64, "maximum": 1920},
                "height": {"type": "integer", "minimum": 64, "maximum": 1080},
            },
        },
        "annotations": _READ,
    },
    {
        "name": "maya_run_script",
        "description": (
            "Run a Python (maya.cmds as cmds) or MEL script in Maya after the user approved it "
            "in DevFlow. Returns what it printed, the value of `result`, or the error."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "purpose": {
                    "type": "string",
                    "description": "What the script changes, in one plain sentence for the user",
                },
                "code": {"type": "string"},
                "language": {"type": "string", "enum": ["python", "mel"], "default": "python"},
            },
            "required": ["purpose", "code"],
        },
        "annotations": _WRITE,
    },
]

Notify = Callable[[str], None]


class Closed(Exception):
    """The client went away or cancelled the call while it waited."""


class MayaTools:
    def __init__(
        self,
        approvals: ApprovalService,
        *,
        port: int = maya_port.DEFAULT_PORT,
        task_id: str | None = None,
        ask: bool = True,
        approval_wait: float = APPROVAL_WAIT,
        poll_seconds: float = 0.4,
    ) -> None:
        self.approvals = approvals
        self.port = port
        self.task_id = task_id
        self.ask = ask
        self.approval_wait = approval_wait
        self.poll_seconds = poll_seconds

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        if name == "maya_status":
            return self._read(maya_port.STATUS, {})
        if name == "maya_scene":
            return self._read(
                maya_port.SCENE,
                {"pattern": str(args.get("pattern") or "*"), "limit": args.get("limit") or 200},
            )
        if name == "maya_capture":
            return self._capture(args)
        if name == "maya_run_script":
            return self._script(args, stop, notify)
        return _text(f"unknown tool {name}", error=True)

    def _read(self, code: str, args: dict[str, Any]) -> dict[str, Any]:
        answer = maya_port.run(code, args=args, undo=False, port=self.port, timeout=60)
        if not answer.get("ok"):
            return _text(str(answer.get("error")), error=True)
        return _text(json.dumps(answer.get("result"), ensure_ascii=False, indent=1))

    def _capture(self, args: dict[str, Any]) -> dict[str, Any]:
        width = min(max(int(args.get("width") or 960), 64), 1920)
        height = min(max(int(args.get("height") or 540), 64), 1080)
        with tempfile.TemporaryDirectory(prefix="devflow-maya-") as tmp:
            path = Path(tmp) / "viewport.png"
            answer = maya_port.run(
                maya_port.CAPTURE,
                args={"path": path.as_posix(), "width": width, "height": height},
                undo=False,
                port=self.port,
                timeout=60,
            )
            if not answer.get("ok"):
                return _text(str(answer.get("error")), error=True)
            if not path.is_file():
                return _text("Maya reported no error but wrote no image", error=True)
            data = base64.b64encode(path.read_bytes()).decode("ascii")
        return {
            "content": [{"type": "image", "data": data, "mimeType": "image/png"}],
            "isError": False,
        }

    def _script(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        code = args.get("code")
        purpose = str(args.get("purpose") or "").strip()
        language = str(args.get("language") or "python")
        if not isinstance(code, str) or not code.strip():
            return _text("code is empty", error=True)
        if len(code) > MAX_CODE:
            return _text(f"the script is longer than {MAX_CODE} characters; split it", error=True)
        if language not in ("python", "mel"):
            return _text("language must be python or mel", error=True)
        if self.ask:
            refused = self._wait_for_user(code, purpose, language, stop, notify)
            if refused is not None:
                return _text(refused, error=True)
        notify("running in Maya")
        answer = maya_port.run(code, language=language, port=self.port)
        parts = [f"printed:\n{answer['stdout']}"] if answer.get("stdout") else []
        if not answer.get("ok"):
            return _text("\n".join([*parts, f"error:\n{answer.get('error')}"]), error=True)
        if answer.get("result") is not None:
            parts.append("result: " + json.dumps(answer["result"], ensure_ascii=False)[:20_000])
        return _text("\n".join(parts) or "done; the script printed nothing and set no `result`")

    def _wait_for_user(
        self, code: str, purpose: str, language: str, stop: threading.Event, notify: Notify
    ) -> str | None:
        """None once the user approved exactly this script, else why it does not run."""
        approval = self.approvals.request(
            category=ActionCategory.EXECUTE_UNTRUSTED_CODE,
            target=f"Maya on {maya_port.HOST}:{self.port}",
            description=f"{purpose or 'no purpose given'}\n\n```{language}\n{code}\n```",
            consequences=(
                "The script runs in your open Maya session with your permissions. It is one "
                "undo step, but files it writes or deletes do not come back with undo."
            ),
            task_id=self.task_id,
            resolution_hint={
                INLINE: "maya_run_script",
                "sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
            },
            pause_task=False,
        )
        started = time.monotonic()
        told = 0.0
        while True:
            current = self.approvals.get(approval.id)
            if current.state == ApprovalState.APPROVED:
                return None
            if current.state != ApprovalState.PENDING:
                note = f" The user wrote: {current.decision_note}" if current.decision_note else ""
                return f"the user did not approve this script; it did not run.{note}"
            waited = time.monotonic() - started
            if stop.is_set() or waited > self.approval_wait:
                try:
                    self.approvals.expire(approval.id, "the waiting tool call ended")
                except InvalidTransitionError:
                    continue  # decided in this instant: honour the decision
                if stop.is_set():
                    raise Closed
                return (
                    f"nobody answered within {self.approval_wait / 60:.0f} minutes, so the script "
                    "did not run. Say in your summary that the change to Maya is still open."
                )
            if waited - told >= PROGRESS_EVERY:
                told = waited
                notify("waiting for the user's approval in DevFlow")
            stop.wait(self.poll_seconds)


def _text(text: str, *, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": error}


def serve(tools: MayaTools, source: BinaryIO | None = None, sink: BinaryIO | None = None) -> None:
    """Answer MCP messages, one JSON object per line, until the client closes its end."""
    source = source or sys.stdin.buffer
    sink = sink or sys.stdout.buffer
    lock = threading.Lock()
    running: dict[Any, threading.Event] = {}
    jobs: queue.Queue[tuple[Any, dict[str, Any], threading.Event] | None] = queue.Queue()

    def send(message: dict[str, Any]) -> None:
        with lock:
            try:
                sink.write(json.dumps({"jsonrpc": "2.0", **message}).encode("utf-8") + b"\n")
                sink.flush()
            except (OSError, ValueError):
                pass  # the client is gone; the read loop ends by itself

    def work() -> None:
        # One call at a time: Maya runs everything on its main thread anyway.
        while (job := jobs.get()) is not None:
            request_id, params, stop = job
            token = (params.get("_meta") or {}).get("progressToken")
            count = iter(range(1, 1_000_000))

            def notify(text: str, token: Any = token, count: Any = count) -> None:
                if token is not None:
                    send(
                        {
                            "method": "notifications/progress",
                            "params": {
                                "progressToken": token,
                                "progress": next(count),
                                "message": text,
                            },
                        }
                    )

            try:
                if stop.is_set():
                    continue
                arguments = params.get("arguments")
                result = tools.call(
                    str(params.get("name")),
                    arguments if isinstance(arguments, dict) else {},
                    stop,
                    notify,
                )
            except Closed:
                continue
            except (DevFlowError, OSError, ValueError, TypeError) as exc:
                result = _text(str(exc), error=True)
            finally:
                running.pop(request_id, None)
            send({"id": request_id, "result": result})

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    for line in source:
        try:
            message = json.loads(line)
        except ValueError:
            send({"id": None, "error": {"code": -32700, "message": "not JSON"}})
            continue
        if not isinstance(message, dict) or "method" not in message:
            continue
        method, request_id = message["method"], message.get("id")
        given = message.get("params")
        params: dict[str, Any] = given if isinstance(given, dict) else {}
        if method == "notifications/cancelled":
            stop = running.get(params.get("requestId"))
            if stop is not None:
                stop.set()
        elif request_id is None:
            continue
        elif method == "initialize":
            asked = params.get("protocolVersion")
            send(
                {
                    "id": request_id,
                    "result": {
                        "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "devflow-maya", "version": __version__},
                        "instructions": INSTRUCTIONS,
                    },
                }
            )
        elif method == "ping":
            send({"id": request_id, "result": {}})
        elif method == "tools/list":
            send({"id": request_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            stop = running[request_id] = threading.Event()
            jobs.put((request_id, params, stop))
        else:
            send({"id": request_id, "error": {"code": -32601, "message": f"no method {method}"}})
    for stop in list(running.values()):
        stop.set()
    jobs.put(None)
    worker.join(5)
