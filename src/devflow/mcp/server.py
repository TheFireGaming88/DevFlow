"""A small MCP server on stdio: one JSON object per line, tools only."""

from __future__ import annotations

import json
import queue
import sys
import threading
from typing import Any, BinaryIO, Protocol

from devflow import __version__
from devflow.errors import DevFlowError
from devflow.policy.inline import Closed, Notify

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


class Toolset(Protocol):
    name: str
    instructions: str
    tools: list[dict[str, Any]]
    workers: int  # how many calls may run at the same time

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]: ...


def text(value: str, *, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": value}], "isError": error}


def serve(tools: Toolset, source: BinaryIO | None = None, sink: BinaryIO | None = None) -> None:
    """Answer messages until the client closes its end."""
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

    def progress(params: dict[str, Any]) -> Notify:
        token = (params.get("_meta") or {}).get("progressToken")
        count = iter(range(1, 1_000_000))

        def notify(message: str) -> None:
            if token is not None:
                body = {"progressToken": token, "progress": next(count), "message": message}
                send({"method": "notifications/progress", "params": body})

        return notify

    def work() -> None:
        while (job := jobs.get()) is not None:
            request_id, params, stop = job
            try:
                if stop.is_set():
                    continue
                arguments = params.get("arguments")
                result = tools.call(
                    str(params.get("name")),
                    arguments if isinstance(arguments, dict) else {},
                    stop,
                    progress(params),
                )
            except Closed:
                continue
            except (DevFlowError, OSError, ValueError, TypeError) as exc:
                result = text(str(exc), error=True)
            finally:
                running.pop(request_id, None)
            send({"id": request_id, "result": result})

    workers = [threading.Thread(target=work, daemon=True) for _ in range(tools.workers)]
    for worker in workers:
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
                        "serverInfo": {"name": tools.name, "version": __version__},
                        "instructions": tools.instructions,
                    },
                }
            )
        elif method == "ping":
            send({"id": request_id, "result": {}})
        elif method == "tools/list":
            send({"id": request_id, "result": {"tools": tools.tools}})
        elif method == "tools/call":
            stop = running[request_id] = threading.Event()
            jobs.put((request_id, params, stop))
        else:
            send({"id": request_id, "error": {"code": -32601, "message": f"no method {method}"}})
    for stop in list(running.values()):
        stop.set()
    for _ in workers:
        jobs.put(None)
    for worker in workers:
        worker.join(5)
