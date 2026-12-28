"""A small MCP client: connect, list the tools, optionally call one, disconnect.

DevFlow uses it to tell the user whether a server really answers before a task
depends on it. During a task Claude Code is the MCP client, not this module.

Protocol: https://modelcontextprotocol.io/specification (JSON-RPC 2.0; one message
per line over stdio, or HTTP POST answered with JSON or an event stream).
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from devflow import __version__
from devflow.core.processes import launch_command, no_window, which
from devflow.core.redaction import redact_text
from devflow.errors import DevFlowError

PROTOCOL_VERSION = "2025-06-18"
DEFAULT_TIMEOUT = 20.0
MAX_TOOLS = 500
ASK_AGAIN = 1.5
MAX_TEXT = 4000
_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


class McpError(DevFlowError):
    """The server could not be reached or answered with an error."""


class McpTimeoutError(McpError):
    """The server is there but did not answer in time."""


@dataclass
class McpTool:
    name: str
    description: str = ""
    read_only: bool | None = None  # the server's own hint, when it gives one

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "read_only": self.read_only}


@dataclass
class ProbeResult:
    ok: bool
    error: str | None = None
    server_name: str | None = None
    server_version: str | None = None
    protocol: str | None = None
    tools: list[McpTool] = field(default_factory=list)
    call_text: str | None = None  # what the health tool said, when one was called
    call_failed: bool = False
    timed_out: bool = False
    seconds: float = 0.0

    @property
    def ready(self) -> bool:
        """The server answers and, as far as DevFlow can tell, so does its application."""
        return self.ok and not self.call_failed

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "ready": self.ready,
            "error": self.error,
            "server_name": self.server_name,
            "server_version": self.server_version,
            "protocol": self.protocol,
            "tools": [t.as_dict() for t in self.tools],
            "call_text": self.call_text,
            "call_failed": self.call_failed,
            "seconds": round(self.seconds, 2),
        }


def expand(value: Any, env: Mapping[str, str]) -> Any:
    """``${VAR}`` and ``${VAR:-default}`` as Claude Code expands them; unset stays as is."""
    if isinstance(value, str):
        return _VAR.sub(
            lambda m: env.get(m[1]) or (m[2] if m[2] is not None else m[0]),
            value,
        )
    if isinstance(value, list):
        return [expand(v, env) for v in value]
    if isinstance(value, dict):
        return {k: expand(v, env) for k, v in value.items()}
    return value


class _Transport(Protocol):
    def request(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]: ...
    def notify(self, method: str, params: dict[str, Any]) -> None: ...
    def negotiated(self, protocol: str) -> None: ...
    def close(self) -> None: ...


def probe(
    definition: dict[str, Any],
    *,
    env: Mapping[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    health_tool: str | None = None,
    cwd: str | None = None,
    good: Callable[[str], bool] | None = None,
    patience: float = 0,
) -> ProbeResult:
    """Connect to a server from its ``.mcp.json`` definition and list its tools.

    ``good``: whether the health tool's answer is the one hoped for; until then it is asked
    again for up to ``patience`` seconds, because the program behind a server that has just
    started needs a moment to find it."""
    started = time.monotonic()
    deadline = started + timeout
    base = dict(os.environ if env is None else env)
    transport: _Transport | None = None
    result = ProbeResult(ok=False)
    try:
        transport = _open(expand(definition, base), base, cwd)
        info = _initialize(transport, deadline)
        server = info.get("serverInfo") or {}
        result.server_name = _short(server.get("name"))
        result.server_version = _short(server.get("version"))
        result.protocol = _short(info.get("protocolVersion"))
        result.tools = _list_tools(transport, deadline)
        if health_tool and any(t.name == health_tool for t in result.tools):
            until = min(deadline - 5, time.monotonic() + patience)  # the last one needs time too
            while True:
                said, failed = _call(transport, health_tool, {}, deadline)
                result.call_text, result.call_failed = said, failed
                if good is None or (not failed and good(said)) or time.monotonic() >= until:
                    break
                time.sleep(ASK_AGAIN)
        result.ok = True
    except McpError as exc:
        result.error = redact_text(str(exc))
        result.timed_out = isinstance(exc, McpTimeoutError)
    finally:
        if transport is not None:
            transport.close()
        result.seconds = time.monotonic() - started
    return result


def _open(definition: dict[str, Any], env: dict[str, str], cwd: str | None) -> _Transport:
    if isinstance(definition.get("command"), str):
        return _Stdio(definition, env, cwd)
    if isinstance(definition.get("url"), str):
        kind = str(definition.get("type") or "http").lower()
        if kind not in ("http", "streamable-http", "streamable_http"):
            raise McpError(f"DevFlow cannot test a server of type {kind!r}; Claude Code may use it")
        return _Http(definition)
    raise McpError("the definition has neither a command nor a url")


def _initialize(transport: _Transport, deadline: float) -> dict[str, Any]:
    info = transport.request(
        "initialize",
        {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "devflow", "version": __version__},
        },
        _left(deadline),
    )
    transport.negotiated(str(info.get("protocolVersion") or PROTOCOL_VERSION))
    transport.notify("notifications/initialized", {})
    return info


def _list_tools(transport: _Transport, deadline: float) -> list[McpTool]:
    tools: list[McpTool] = []
    cursor: str | None = None
    while len(tools) < MAX_TOOLS:
        params = {"cursor": cursor} if cursor else {}
        page = transport.request("tools/list", params, _left(deadline))
        for item in page.get("tools") or []:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            hints = item.get("annotations")
            hint = hints.get("readOnlyHint") if isinstance(hints, dict) else None
            tools.append(
                McpTool(
                    item["name"],
                    str(item.get("description") or "").strip()[:300],
                    hint if isinstance(hint, bool) else None,
                )
            )
        cursor = page.get("nextCursor")
        if not isinstance(cursor, str) or not cursor:
            break
    return tools


class Connection:
    """A server that stays connected, for DevFlow's own tools that work through another
    program's server."""

    def __init__(self, definition: dict[str, Any], *, timeout: float = DEFAULT_TIMEOUT) -> None:
        env = dict(os.environ)
        self._transport = _open(expand(definition, env), env, None)
        try:
            _initialize(self._transport, time.monotonic() + timeout)
        except McpError:
            self._transport.close()
            raise

    def tools(self, timeout: float = DEFAULT_TIMEOUT) -> list[dict[str, Any]]:
        """The tools as the server describes them."""
        found: list[dict[str, Any]] = []
        cursor: str | None = None
        while len(found) < MAX_TOOLS:
            page = self._transport.request(
                "tools/list", {"cursor": cursor} if cursor else {}, timeout
            )
            found += [t for t in page.get("tools") or [] if isinstance(t, dict)]
            cursor = page.get("nextCursor")
            if not isinstance(cursor, str) or not cursor:
                break
        return found

    def answer(self, name: str, arguments: dict[str, Any], timeout: float) -> dict[str, Any]:
        """A tool's whole answer, pictures included."""
        return self._transport.request(
            "tools/call", {"name": name, "arguments": arguments}, timeout
        )

    def call(self, name: str, arguments: dict[str, Any], timeout: float) -> tuple[str, bool]:
        """What a tool said, whole and as it is, and whether it failed."""
        answer = self.answer(name, arguments, timeout)
        return _texts(answer), bool(answer.get("isError"))

    def close(self) -> None:
        self._transport.close()


def _texts(answer: dict[str, Any]) -> str:
    return "\n".join(
        str(c.get("text") or "")
        for c in answer.get("content") or []
        if isinstance(c, dict) and c.get("type") == "text"
    )


def _call(
    transport: _Transport, name: str, arguments: dict[str, Any], deadline: float
) -> tuple[str, bool]:
    try:
        answer = transport.request(
            "tools/call", {"name": name, "arguments": arguments}, _left(deadline)
        )
    except McpError as exc:
        return str(exc), True
    return redact_text(_texts(answer)[:MAX_TEXT]), bool(answer.get("isError"))


def _console_text(data: bytes) -> str:
    """Windows' own programs, cmd.exe among them, write in the console's code page."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        encoding = "oem" if sys.platform == "win32" else "utf-8"
        return data.decode(encoding, errors="replace")


def _left(deadline: float) -> float:
    return max(0.1, deadline - time.monotonic())


def _short(value: Any) -> str | None:
    return str(value)[:120] if value is not None else None


def _result(message: dict[str, Any], method: str) -> dict[str, Any]:
    error = message.get("error")
    if isinstance(error, dict):
        raise McpError(f"{method} was refused: {str(error.get('message'))[:500]}")
    result = message.get("result")
    return result if isinstance(result, dict) else {}


class _Stdio:
    def __init__(self, definition: dict[str, Any], env: dict[str, str], cwd: str | None) -> None:
        command = str(definition["command"])
        extra = definition.get("env")
        if isinstance(extra, dict):
            env = {**env, **{str(k): str(v) for k, v in extra.items()}}
        exe = which(command, env)
        if exe is None:
            raise McpError(f"{command} was not found on this computer")
        args = [str(a) for a in definition.get("args") or []]
        kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        else:
            kwargs["start_new_session"] = True
        try:
            self.proc = subprocess.Popen(
                [*launch_command(exe), *args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                cwd=cwd,
                **kwargs,
            )
        except OSError as exc:
            raise McpError(f"could not start {command}: {exc}") from exc
        self.next_id = 0
        # Several calls may wait at the same time; each has its own place for the answer.
        self.waiting: dict[int, queue.Queue[dict[str, Any] | None]] = {}
        self.over = False
        self._lock, self._out = threading.Lock(), threading.Lock()
        self.stderr = b""
        threading.Thread(target=self._read, daemon=True).start()
        self._errors = threading.Thread(target=self._read_errors, daemon=True)
        self._errors.start()

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue  # a server that logs to stdout; the protocol lines still count
            if not isinstance(message, dict):
                continue
            if "method" in message:
                with contextlib.suppress(McpError):
                    self._answer(message)
                continue
            with self._lock:
                box = self.waiting.get(message.get("id"))  # type: ignore[arg-type]
            if box is not None:
                box.put(message)
        with self._lock:
            self.over = True
            for box in self.waiting.values():
                box.put(None)

    def _read_errors(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self.stderr = (self.stderr + line)[-2000:]

    def _send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        try:
            with self._out:
                self.proc.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
                self.proc.stdin.flush()
        except (OSError, ValueError) as exc:  # ValueError: closed on this side
            raise McpError(self._ended()) from exc

    def _ended(self) -> str:
        self._errors.join(1)
        detail = _console_text(self.stderr).strip()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.proc.wait(1)  # its output closes a moment before the program ends
        code = self.proc.poll()
        text = "the server program ended" + (f" with exit code {code}" if code is not None else "")
        return f"{text}: {detail[-600:]}" if detail else text

    def request(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        box: queue.Queue[dict[str, Any] | None] = queue.Queue()
        with self._lock:
            self.next_id += 1
            wanted = self.next_id
            self.waiting[wanted] = box
            if self.over:
                box.put(None)
        try:
            self._send({"jsonrpc": "2.0", "id": wanted, "method": method, "params": params})
            message = box.get(timeout=max(0.05, timeout))
        except queue.Empty:
            raise McpTimeoutError(f"no answer to {method} within {timeout:.0f}s") from None
        finally:
            with self._lock:
                self.waiting.pop(wanted, None)
        if message is None:
            raise McpError(self._ended())
        return _result(message, method)

    def _answer(self, message: dict[str, Any]) -> None:
        """Requests from the server: a ping is answered, anything else is declined."""
        if "method" not in message or "id" not in message:
            return
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": message["id"]}
        if message["method"] == "ping":
            reply["result"] = {}
        else:
            reply["error"] = {"code": -32601, "message": "not supported by this client"}
        self._send(reply)

    def notify(self, method: str, params: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def negotiated(self, protocol: str) -> None:
        pass

    def close(self) -> None:
        # The protocol's shutdown for stdio: close its input, wait, then stop it.
        proc = self.proc
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(2)
            return
        except subprocess.TimeoutExpired:
            pass
        if sys.platform == "win32":
            # The definition may start a script (cmd.exe /c ...): end its children too.
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                check=False,
                creationflags=no_window(),
            )
        else:
            import signal

            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
        proc.wait(5)


class _Http:
    def __init__(self, definition: dict[str, Any]) -> None:
        self.url = str(definition["url"])
        parts = urlsplit(self.url)
        if parts.scheme not in ("http", "https"):
            raise McpError(f"unsupported url scheme {parts.scheme!r}")
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        extra = definition.get("headers")
        if isinstance(extra, dict):
            self.headers.update({str(k): str(v) for k, v in extra.items()})
        self.session: str | None = None
        self.next_id = 0
        # A proxy cannot reach a server on this computer.
        local = parts.hostname in ("127.0.0.1", "localhost", "::1")
        handlers = [urllib.request.ProxyHandler({})] if local else []
        self.opener = urllib.request.build_opener(*handlers)

    def _post(self, message: dict[str, Any], timeout: float) -> Iterator[dict[str, Any]]:
        headers = dict(self.headers)
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        request = urllib.request.Request(
            self.url, data=json.dumps(message).encode("utf-8"), headers=headers, method="POST"
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                self.session = response.headers.get("Mcp-Session-Id") or self.session
                if "text/event-stream" in (response.headers.get("Content-Type") or ""):
                    yield from _events(response)
                    return
                body = response.read(16 * 1024 * 1024)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise McpError(
                    f"the server refused the token (HTTP {exc.code}); copy a fresh one"
                ) from exc
            detail = exc.read(400).decode("utf-8", errors="replace").strip()
            raise McpError(f"HTTP {exc.code} from {self.url}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, TimeoutError):
                raise McpTimeoutError(f"no answer from {self.url} within {timeout:.0f}s") from exc
            raise McpError(f"nothing answers at {self.url} ({reason})") from exc
        if not body.strip():
            return
        try:
            data = json.loads(body)
        except ValueError as exc:
            raise McpError(f"{self.url} did not answer with JSON; is it an MCP server?") from exc
        yield from (m for m in (data if isinstance(data, list) else [data]) if isinstance(m, dict))

    def request(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        self.next_id += 1
        wanted = self.next_id
        message = {"jsonrpc": "2.0", "id": wanted, "method": method, "params": params}
        for answer in self._post(message, timeout):
            if answer.get("id") == wanted and "method" not in answer:
                return _result(answer, method)
        raise McpError(f"the server ended its answer to {method} without a result")

    def notify(self, method: str, params: dict[str, Any]) -> None:
        for _ in self._post({"jsonrpc": "2.0", "method": method, "params": params}, 10):
            pass

    def negotiated(self, protocol: str) -> None:
        self.headers["MCP-Protocol-Version"] = protocol

    def close(self) -> None:
        if not self.session:
            return
        headers = {**self.headers, "Mcp-Session-Id": self.session}
        request = urllib.request.Request(self.url, headers=headers, method="DELETE")
        # Ending a session is optional for a server.
        with contextlib.suppress(urllib.error.URLError, TimeoutError, OSError):
            self.opener.open(request, timeout=3).close()


def _events(response: Any) -> Iterator[dict[str, Any]]:
    """The JSON messages of a server-sent event stream."""
    data: list[str] = []
    for raw in response:
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        if line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
        elif not line and data:
            try:
                message = json.loads("\n".join(data))
            except ValueError:
                message = None
            data = []
            if isinstance(message, dict):
                yield message
    if data:
        try:
            message = json.loads("\n".join(data))
        except ValueError:
            return
        if isinstance(message, dict):
            yield message
