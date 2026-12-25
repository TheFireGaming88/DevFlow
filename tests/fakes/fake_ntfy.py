"""A small ntfy server on 127.0.0.1: publishing, streaming with ``since``, attachments for
what is over 4096 bytes, refusals, and an end and a new start on the same port.

Also answers as an HTTP proxy would, for the test of the system's proxy.
"""

from __future__ import annotations

import json
import re
import secrets
import select
import socket
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

INLINE_BYTES = 4096
WAIT = 60.0  # a loaded computer; it ends as soon as there is something


class FakeNtfy:
    def __init__(self) -> None:
        self.changed = threading.Condition()
        self.messages: list[dict[str, Any]] = []
        self.files: dict[str, bytes] = {}
        self.posts: list[tuple[float, str, dict[str, str]]] = []  # each try, refused or not
        self.streams: list[tuple[list[str], str]] = []  # topics and ``since`` of each
        self.open_streams = 0
        self.hosts: set[str] = set()  # asked for as a proxy
        self.refuse: list[int] = []  # HTTP codes for the next publishes
        self.refuse_all: int | None = None
        self.quiet = False  # accept a stream and say nothing at all
        self.lose_answers = 0  # take this many messages and end the connection instead
        self.port = 0
        self.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        fake = self

        class Handler(_Handler):
            ntfy = fake

        self.running = True
        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        with self.changed:
            self.running = False
            self.changed.notify_all()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
        self.until(lambda: self.open_streams == 0)

    def add(self, topic: str, body: bytes) -> dict[str, Any]:
        event: dict[str, Any] = {
            "id": secrets.token_hex(6),
            "time": int(time.time()),
            "event": "message",
            "topic": topic,
            "message": body.decode("utf-8", "replace"),
        }
        if len(body) > INLINE_BYTES:
            self.files[event["id"]] = body
            url = f"{self.url}/file/{event['id']}.txt"
            event["message"] = "You received a file: attachment.txt"
            event["attachment"] = {"name": "attachment.txt", "size": len(body), "url": url}
        with self.changed:
            self.messages.append(event)
            self.changed.notify_all()
        return event

    def body(self, event: dict[str, Any]) -> str:
        if "attachment" in event:
            return self.files[event["id"]].decode()
        return str(event["message"])

    def until(self, true: Callable[[], Any], timeout: float = WAIT) -> Any:
        """Wait until ``true`` gives something; it is asked again after each change."""
        end = time.monotonic() + timeout
        with self.changed:
            while not (found := true()):
                left = end - time.monotonic()
                assert left > 0, "waited in vain"
                self.changed.wait(min(left, 0.02))
            return found

    def on(self, *topics: str) -> bool:
        """Whether someone listens to these topics now."""
        return self.open_streams > 0 and set(topics) <= set(self.streams[-1][0])


class _Handler(BaseHTTPRequestHandler):
    ntfy: FakeNtfy
    protocol_version = "HTTP/1.1"

    def _path(self) -> Any:
        parts = urlsplit(self.path)
        if parts.netloc:
            self.ntfy.hosts.add(parts.netloc)
        return parts

    def _answer(self, code: int, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        topic = self._path().path.strip("/")
        body = self.rfile.read(int(self.headers["Content-Length"]))
        ntfy = self.ntfy
        with ntfy.changed:
            ntfy.posts.append((time.monotonic(), topic, dict(self.headers)))
            code = ntfy.refuse.pop(0) if ntfy.refuse else ntfy.refuse_all
            ntfy.changed.notify_all()
        if code:
            self._answer(code, b'{"error":"no"}')
            return
        event = ntfy.add(topic, body)
        with ntfy.changed:
            lost, ntfy.lose_answers = ntfy.lose_answers > 0, max(ntfy.lose_answers - 1, 0)
        if lost:
            self.close_connection = True
        else:
            self._answer(200, json.dumps(event).encode())

    def do_GET(self) -> None:
        parts = self._path()
        if parts.path.startswith("/file/"):
            data = self.ntfy.files.get(parts.path.removeprefix("/file/").removesuffix(".txt"))
            self._answer(200 if data else 404, data or b"")
            return
        topics = parts.path.strip("/").removesuffix("/json").split(",")
        since = parse_qs(parts.query).get("since", [""])[0]
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        self._stream(topics, since)

    def _stream(self, topics: list[str], since: str) -> None:
        ntfy = self.ntfy
        with ntfy.changed:
            ntfy.streams.append((topics, since))
            ntfy.open_streams += 1
            ntfy.changed.notify_all()
            place = self._first(since)
        try:
            if not ntfy.quiet:
                self._say({"id": secrets.token_hex(6), "event": "open", "topic": ",".join(topics)})
            while True:
                with ntfy.changed:
                    if place >= len(ntfy.messages):
                        ntfy.changed.wait(0.03)
                    new, place = ntfy.messages[place:], len(ntfy.messages)
                    if not ntfy.running:
                        return
                for event in new:
                    if event["topic"] in topics and not ntfy.quiet:
                        self._say(event)
                if self._left():
                    return
        except OSError:
            pass
        finally:
            with ntfy.changed:
                ntfy.open_streams -= 1
                ntfy.changed.notify_all()

    def _first(self, since: str) -> int:
        """Where to begin; like ntfy, everything when it does not know the message id."""
        messages = self.ntfy.messages
        if re.fullmatch(r"\d+s", since):
            oldest = int(time.time() - int(since[:-1]))  # whole seconds, like ntfy
            return next((n for n, m in enumerate(messages) if m["time"] >= oldest), len(messages))
        return next((n + 1 for n, m in enumerate(messages) if m["id"] == since), 0)

    def _say(self, event: dict[str, Any]) -> None:
        line = json.dumps(event).encode() + b"\n"
        self.wfile.write(f"{len(line):x}\r\n".encode() + line + b"\r\n")
        self.wfile.flush()

    def _left(self) -> bool:
        """Whether the listener closed its side."""
        ready, _, _ = select.select([self.connection], [], [], 0)
        return bool(ready) and self.connection.recv(1, socket.MSG_PEEK) == b""

    def log_message(self, *args: Any) -> None:
        pass
