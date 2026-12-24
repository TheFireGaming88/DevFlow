"""A browser without a window, driven through the Chrome DevTools Protocol.

The protocol is documented at https://chromedevtools.github.io/devtools-protocol/. The
browser gets an empty profile of its own that is deleted afterwards, listens on a port of
this computer that it chooses itself, and reaches nothing but DevFlow's own small server.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from devflow.core.processes import kill_tree, never, no_window
from devflow.errors import DevFlowError

START_SECONDS = 30.0
ANSWER_SECONDS = 60.0
# Every name but this computer's leads nowhere: a page cannot send the project's files away,
# and it looks the same without a network.
OFFLINE = "MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"


class BrowserError(DevFlowError):
    """The page could not be shown."""


class Socket:
    """The client's side of a WebSocket (RFC 6455) to this computer."""

    def __init__(self, port: int, path: str) -> None:
        self.conn = socket.create_connection(("127.0.0.1", port), timeout=ANSWER_SECONDS)
        self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.file = self.conn.makefile("rb")
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        self.conn.sendall(
            f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n".encode()
        )
        status = self.file.readline()
        while self.file.readline() not in (b"\r\n", b""):
            pass
        if b" 101 " not in status:
            raise BrowserError(f"the browser refused the connection: {status!r}")

    def send(self, text: str) -> None:
        self._frame(0x1, text.encode("utf-8"))

    def _frame(self, opcode: int, data: bytes) -> None:
        size = len(data)
        head = bytes([0x80 | opcode])
        if size < 126:
            head += bytes([0x80 | size])
        elif size < 1 << 16:
            head += bytes([0x80 | 126]) + struct.pack(">H", size)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", size)
        # The mask protects proxies between a browser and a server; there is none here, but
        # the protocol wants one. All zeros is a valid mask and leaves the data as it is.
        self.conn.sendall(head + b"\0\0\0\0" + data)

    def receive(self) -> str:
        message = b""
        while True:
            first, second = self._exactly(2)
            size = second & 0x7F
            if size == 126:
                (size,) = struct.unpack(">H", self._exactly(2))
            elif size == 127:
                (size,) = struct.unpack(">Q", self._exactly(8))
            data = self._exactly(size)
            opcode = first & 0x0F
            if opcode == 0x8:
                raise BrowserError("the browser closed the connection")
            if opcode == 0x9:
                self._frame(0xA, data)
            elif opcode in (0x0, 0x1):
                message += data
                if first & 0x80:
                    return message.decode("utf-8")

    def _exactly(self, size: int) -> bytes:
        data = self.file.read(size)
        if data is None or len(data) != size:
            raise BrowserError("the browser ended")
        return data

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self.file.close()
            self.conn.close()


class Browser:
    """One page in a browser without a window. Use it with ``with``."""

    def __init__(self, program: Path, *, stopped: Callable[[], bool] = never) -> None:
        self.stopped = stopped
        self.errors: list[str] = []  # what the page's own scripts complained about
        self.profile = Path(tempfile.mkdtemp(prefix="devflow-page-"))
        self._count = 0
        self._session: str | None = None
        self._events: list[dict[str, Any]] = []
        command = [
            str(program),
            "--headless=new",
            "--remote-debugging-port=0",
            f"--user-data-dir={self.profile}",
            f"--host-resolver-rules={OFFLINE}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--hide-scrollbars",
            "--mute-audio",
            "--force-color-profile=srgb",
            "--allow-pre-commit-input",
            "--enable-unsafe-swiftshader",  # 3D without a graphics card, for the project's pages
            "about:blank",
        ]
        if sys.platform != "win32" and os.geteuid() == 0:
            command.insert(1, "--no-sandbox")  # Chromium does not start as root with it
        self._said = tempfile.TemporaryFile()  # noqa: SIM115 - closed with the browser
        self.proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=self._said,
            creationflags=no_window(),
            start_new_session=sys.platform != "win32",
        )
        try:
            self.socket = Socket(*self._address())
            target = self.call("Target.createTarget", url="about:blank")["targetId"]
            attached = self.call("Target.attachToTarget", targetId=target, flatten=True)
            self._session = attached["sessionId"]
            for domain in ("Page", "Runtime"):
                self.call(f"{domain}.enable")
        except BaseException:
            self.close()
            raise

    def _address(self) -> tuple[int, str]:
        """Where the browser listens: it writes that into its profile once it is ready."""
        told = self.profile / "DevToolsActivePort"
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline and not self.stopped():
            with contextlib.suppress(OSError, ValueError):
                port, path = told.read_text(encoding="utf-8").split("\n")[:2]
                return int(port), path.strip()
            if self.proc.poll() and not told.exists():
                # Ended well it may have handed over to a second process, which writes the
                # file; ended with an error it is over.
                raise BrowserError(f"the browser ended at once{self._reason()}")
            time.sleep(0.05)
        raise BrowserError(
            f"the browser did not start within {START_SECONDS:.0f} seconds{self._reason()}"
        )

    def _reason(self) -> str:
        """The last thing the browser complained about."""
        self._said.seek(0)
        lines = self._said.read()[-20_000:].decode("utf-8", errors="replace").splitlines()
        said = [line for line in lines if ":FATAL:" in line or ":ERROR:" in line] or lines
        return f": {said[-1].strip()[:400]}" if said else ""

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        self._count += 1
        number = self._count
        message: dict[str, Any] = {"id": number, "method": method, "params": params}
        if self._session:
            message["sessionId"] = self._session
        self.socket.send(json.dumps(message))
        while True:
            answer = self._next()
            if answer.get("id") == number:
                if "error" in answer:
                    raise BrowserError(f"{method}: {answer['error'].get('message')}")
                result: dict[str, Any] = answer.get("result") or {}
                return result

    def _next(self) -> dict[str, Any]:
        if self.stopped():
            raise BrowserError("stopped")
        try:
            answer: dict[str, Any] = json.loads(self.socket.receive())
        except TimeoutError as exc:
            raise BrowserError(f"the page did not answer for {ANSWER_SECONDS:.0f} seconds") from exc
        except OSError as exc:
            raise BrowserError(f"the browser ended: {exc}") from exc
        if "method" in answer:
            self._note(answer)
            self._events.append(answer)
            del self._events[:-200]
        return answer

    def _note(self, event: dict[str, Any]) -> None:
        params = event.get("params") or {}
        said = ""
        if event["method"] == "Runtime.exceptionThrown":
            details = params.get("exceptionDetails") or {}
            said = (details.get("exception") or {}).get("description") or details.get("text") or ""
        elif event["method"] == "Runtime.consoleAPICalled" and params.get("type") == "error":
            said = " ".join(
                str(a.get("value", a.get("description", ""))) for a in params.get("args") or []
            )
        if said and said not in self.errors:
            self.errors.append(said[:500])

    def wait_for(self, method: str) -> None:
        while not any(e["method"] == method for e in self._events):
            self._next()

    def run(self, expression: str) -> Any:
        """The value of a JavaScript expression in the page; a promise is waited for."""
        done = self.call(
            "Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True
        )
        if "exceptionDetails" in done:
            details = done["exceptionDetails"]
            said = (details.get("exception") or {}).get("description") or details.get("text")
            raise BrowserError(f"the page failed: {str(said)[:1000]}")
        return (done.get("result") or {}).get("value")

    def close(self) -> None:
        if hasattr(self, "socket"):
            self.socket.close()
        kill_tree(self.proc)
        self._said.close()
        for _ in range(20):  # Windows lets go of the files a moment later
            shutil.rmtree(self.profile, ignore_errors=True)
            if not self.profile.exists():
                break
            time.sleep(0.1)

    def __enter__(self) -> Browser:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def start(programs: Sequence[Path], *, stopped: Callable[[], bool] = never) -> Browser:
    """The first of the browsers on this computer that starts."""
    problems = []
    for program in programs:
        try:
            return Browser(program, stopped=stopped)
        except (BrowserError, OSError) as exc:
            if stopped():
                raise
            problems.append(f"{program}: {exc}")
    raise BrowserError("; ".join(problems))
