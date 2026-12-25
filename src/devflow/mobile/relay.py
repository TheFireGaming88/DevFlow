"""The connection to the ntfy server between the PC and the phones.

One thread listens to every topic over one streaming request; another one publishes, one
message after the other. Neither knows what the messages say. Connections go through the
system's proxy, if there is one.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from devflow.core.logging_setup import get_logger

log = get_logger("mobile.relay")

USER_AGENT = "DevFlow"
SILENCE_SECONDS = 100.0  # ntfy says something every 45 seconds
RETRY_SECONDS = (1.0, 2.0, 5.0, 15.0, 30.0, 60.0)
LIMIT_SECONDS = (10.0, 60.0, 300.0, 900.0)  # after HTTP 429
NETWORK_LOOK_SECONDS = 2.0  # while waiting to connect
STEADY_SECONDS = 60.0  # a connection that held this long starts the waits over
POST_SECONDS = 20.0
KEEP_SECONDS = 6 * 3600.0  # how long a message waits for the network
MAX_WAITING = 100
MAX_ATTACHMENT = 3 * 1024 * 1024
MAX_LINE = 256 * 1024
FETCH_WAITS = (0.5, 2.0, None)


class Problem(NamedTuple):
    kind: str  # "network", "limit" or "server"
    detail: str


@dataclass(frozen=True)
class _Outgoing:
    topic: str = field(repr=False)
    envelope: str = field(repr=False)
    live: bool
    until: float


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # it then ends as an HTTP error


def _open(url: str, timeout: float, data: bytes | None = None) -> http.client.HTTPResponse:
    headers = {"User-Agent": USER_AGENT}
    if data is not None:
        headers |= {"Content-Type": "text/plain", "Firebase": "no"}
    # Made anew each time: the system's proxy can change while DevFlow runs.
    opener = urllib.request.build_opener(_NoRedirects)
    response: http.client.HTTPResponse = opener.open(
        urllib.request.Request(url, data=data, headers=headers), timeout=timeout
    )
    return response


def _has_network() -> bool:
    """Whether the system knows a way out. Nothing is sent: UDP only picks the route."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return False
    return True


def _origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc


class Relay:
    """``receive(topic, envelope)`` gets what arrives, ``sent()`` is told of each message
    that left, and ``missed()`` when a live one could not be delivered."""

    def __init__(
        self,
        url: str,
        *,
        receive: Callable[[str, str], None],
        sent: Callable[[], None],
        missed: Callable[[], None],
    ) -> None:
        self.url = url
        self.connected = False
        self._receive, self._sent, self._missed = receive, sent, missed
        self._topics: Sequence[str] = ()
        self._started = time.time()
        self._last: str | None = None  # the last message the relay handed over
        self._stream: http.client.HTTPResponse | None = None
        self._stream_lock = threading.Lock()
        self._again = threading.Event()  # connect anew now
        self._hurry = threading.Event()  # publish anew now
        self._stopped = threading.Event()
        self._queue: deque[_Outgoing] = deque()
        self._ready = threading.Condition()
        self._listening: Problem | None = None
        self._publishing: Problem | None = None
        self._threads = [
            threading.Thread(target=self._listen, name="devflow-phone-listen", daemon=True),
            threading.Thread(target=self._publish, name="devflow-phone-send", daemon=True),
        ]

    @property
    def problem(self) -> Problem | None:
        return self._listening or self._publishing

    def start(self, topics: Sequence[str]) -> None:
        self._topics = topics
        for thread in self._threads:
            thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        """End both threads; what waits is still sent if that works at once."""
        self._stopped.set()
        self.wake()
        with self._ready:
            self._ready.notify_all()
        for thread in self._threads:
            thread.join(timeout)

    def watch(self, topics: Sequence[str]) -> None:
        if list(topics) != list(self._topics):
            self._topics = topics
            self._reconnect()

    def wake(self) -> None:
        """The computer slept or the network changed: open connections are likely dead."""
        self._hurry.set()
        self._reconnect()

    def waiting(self) -> bool:
        return bool(self._queue)

    def publish(self, topic: str, envelope: str, *, live: bool = False) -> None:
        """Send after what is already waiting. ``live``: worth sending now or never."""
        with self._ready:
            if len(self._queue) >= MAX_WAITING:
                del self._queue[1]  # not the first, which may be on its way
            self._queue.append(_Outgoing(topic, envelope, live, time.monotonic() + KEEP_SECONDS))
            self._ready.notify_all()

    # --- listening -----------------------------------------------------------------

    def _listen(self) -> None:
        tries = 0
        while not self._stopped.is_set():
            self._again.clear()
            begun = time.monotonic()
            try:
                self._follow()
                problem = Problem("network", "the connection ended")
            except urllib.error.HTTPError as exc:
                exc.close()
                problem = Problem("limit" if exc.code == 429 else "server", f"HTTP {exc.code}")
            except (OSError, http.client.HTTPException, ValueError) as exc:
                problem = Problem("network", str(exc) or type(exc).__name__)
            self.connected = False
            if self._again.is_set():
                continue
            self._listening = problem
            log.info("the phone relay is not connected: %s", problem.detail)
            if time.monotonic() - begun > STEADY_SECONDS:
                tries = 0
            waits = LIMIT_SECONDS if problem.kind == "limit" else RETRY_SECONDS
            self._wait_to_retry(waits[min(tries, len(waits) - 1)])
            tries += 1

    def _follow(self) -> None:
        """Hand over what arrives until the connection ends or ``_again`` is set."""
        since = self._last or f"{int(time.time() - self._started) + 1}s"
        url = f"{self.url}/{','.join(self._topics)}/json?since={since}"
        with _open(url, SILENCE_SECONDS) as stream:
            with self._stream_lock:
                self._stream = stream
            try:
                while not self._again.is_set() and (line := stream.readline(MAX_LINE)):
                    event = json.loads(line)
                    self.connected, self._listening = True, None
                    if event.get("event") == "message":
                        self._take(event)
                        self._last = event["id"]
            finally:
                with self._stream_lock:
                    self._stream = None

    def _take(self, event: dict[str, Any]) -> None:
        text = event.get("message")
        if isinstance(event.get("attachment"), dict):  # over 4096 bytes: kept as a file
            text = self._fetch(str(event["attachment"].get("url")))
        if not isinstance(text, str):
            return
        try:
            self._receive(str(event.get("topic")), text)
        except Exception:
            log.exception("a message from a phone could not be handled")

    def _fetch(self, url: str) -> str | None:
        if _origin(url) != _origin(self.url):
            log.warning("ignored an attachment that is not on the relay")
            return None
        for wait in FETCH_WAITS:
            try:
                with _open(url, POST_SECONDS) as response:
                    data = response.read(MAX_ATTACHMENT + 1)
                return data.decode("ascii") if len(data) <= MAX_ATTACHMENT else None
            except (OSError, http.client.HTTPException, UnicodeDecodeError) as exc:
                log.info("an attachment could not be read: %s", exc)
                if wait is None or self._stopped.wait(wait):
                    break
        return None

    def _reconnect(self) -> None:
        self._again.set()
        with self._stream_lock:
            if self._stream is None:
                return
            # The listening thread waits in a read, which only the socket itself can end.
            with contextlib.suppress(OSError, ValueError, AttributeError):
                same = socket.fromfd(self._stream.fileno(), socket.AF_INET, socket.SOCK_STREAM)
                with same:
                    same.shutdown(socket.SHUT_RDWR)

    def _wait_to_retry(self, seconds: float) -> None:
        offline = not _has_network()
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if self._again.wait(min(left, NETWORK_LOOK_SECONDS)) or (offline and _has_network()):
                return

    # --- publishing ----------------------------------------------------------------

    def _publish(self) -> None:
        tries = 0
        while True:
            with self._ready:
                self._ready.wait_for(lambda: self._queue or self._stopped.is_set())
                if not self._queue:
                    return
                item = self._queue[0]
            self._hurry.clear()
            problem, again = self._post(item)
            self._publishing = problem
            keep = again and not item.live and time.monotonic() < item.until
            if not keep:
                with self._ready:
                    self._queue.popleft()
                if problem and item.live:
                    self._missed()
            if not again:
                tries = 0
                continue
            if self._stopped.is_set():
                return
            waits = LIMIT_SECONDS if problem and problem.kind == "limit" else RETRY_SECONDS
            self._hurry.wait(waits[min(tries, len(waits) - 1)])
            tries += 1

    def _post(self, item: _Outgoing) -> tuple[Problem | None, bool]:
        """What went wrong, and whether it can work later."""
        try:
            with _open(f"{self.url}/{item.topic}", POST_SECONDS, item.envelope.encode()):
                pass
        except urllib.error.HTTPError as exc:
            exc.close()
            log.warning("the phone relay refused a message: HTTP %d", exc.code)
            if exc.code == 429:
                return Problem("limit", "HTTP 429"), True
            return Problem("server", f"HTTP {exc.code}"), exc.code >= 500
        except (OSError, http.client.HTTPException) as exc:
            if not isinstance(exc, urllib.error.URLError):  # it left; only the answer is missing
                self._count()
            return Problem("network", str(exc) or type(exc).__name__), True
        self._count()
        return None, False

    def _count(self) -> None:
        try:
            self._sent()
        except Exception:  # a full disk or a locked file: the messages go on
            log.exception("a message to a phone could not be counted")
