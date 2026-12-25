"""The connection to the ntfy server, against a small one on loopback."""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Iterator

import pytest

from devflow.mobile import relay as relay_module
from devflow.mobile.relay import Relay
from tests.fakes.fake_ntfy import FakeNtfy


@pytest.fixture
def ntfy(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeNtfy]:
    monkeypatch.setattr(relay_module, "RETRY_SECONDS", (0.05,))
    monkeypatch.setattr(relay_module, "FETCH_WAITS", (0.01, None))
    fake = FakeNtfy()
    yield fake
    if fake.running:
        fake.stop()


class Client:
    """A relay with what it heard."""

    def __init__(self, url: str) -> None:
        self.heard: queue.Queue[tuple[str, str]] = queue.Queue()
        self.sent = self.missed = 0
        self.relay = Relay(url, receive=self._heard, sent=self._sent, missed=self._missed)

    def _heard(self, topic: str, text: str) -> None:
        self.heard.put((topic, text))
        if text == "break":
            raise RuntimeError("the service has a fault")

    def _sent(self) -> None:
        self.sent += 1

    def _missed(self) -> None:
        self.missed += 1

    def next(self) -> tuple[str, str]:
        return self.heard.get(timeout=10)


@pytest.fixture
def client(ntfy: FakeNtfy) -> Iterator[Client]:
    client = Client(ntfy.url)
    yield client
    client.relay.stop()
    assert not any(t.name.startswith("devflow-phone") for t in threading.enumerate())


def test_one_stream_for_all_topics_and_nothing_lost_between_two(
    ntfy: FakeNtfy, client: Client
) -> None:
    ntfy.add("one", b"from before")
    ntfy.messages[0]["time"] -= 60
    client.relay.start(["one", "two"])
    ntfy.until(lambda: ntfy.on("one", "two"))
    ntfy.until(lambda: client.relay.connected)
    ntfy.add("one", b"a")
    ntfy.add("three", b"not ours")
    ntfy.add("two", b"break")  # a fault of the service does not end the thread
    assert [client.next(), client.next()] == [("one", "a"), ("two", "break")]
    client.relay.watch(["one", "two", "three"])
    ntfy.add("three", b"in between")  # maybe before the new stream is there
    assert client.next() == ("three", "in between")
    assert len(ntfy.streams) == 2 and ntfy.streams[0][1].endswith("s")
    assert ntfy.streams[1][1] == ntfy.messages[3]["id"]  # goes on after the last one it had
    client.relay.watch(["one", "two", "three"])  # the same: no new stream
    ntfy.add("one", b"b")
    assert client.next() == ("one", "b") and len(ntfy.streams) == 2


def test_it_comes_back_after_the_relay_was_gone(ntfy: FakeNtfy, client: Client) -> None:
    client.relay.start(["t"])
    ntfy.until(lambda: ntfy.on("t"))
    ntfy.add("t", b"first")
    assert client.next() == ("t", "first")
    ntfy.stop()
    ntfy.until(lambda: client.relay.problem)
    problem = client.relay.problem
    assert problem and problem.kind == "network" and not client.relay.connected
    client.relay.publish("out", "said while it was gone")
    ntfy.until(lambda: client.relay.waiting())
    ntfy.add("t", b"meanwhile")  # the server kept it
    ntfy.start()
    assert client.next() == ("t", "meanwhile")
    ntfy.until(lambda: client.sent == 1)
    assert ntfy.messages[-1]["message"] == "said while it was gone"
    ntfy.until(lambda: client.relay.problem is None and client.relay.connected)


def test_a_silent_connection_is_dead(
    ntfy: FakeNtfy, client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(relay_module, "SILENCE_SECONDS", 0.2)
    ntfy.quiet = True
    client.relay.start(["t"])
    ntfy.until(lambda: len(ntfy.streams) >= 2)
    assert not client.relay.connected
    monkeypatch.setattr(relay_module, "SILENCE_SECONDS", 10)
    ntfy.quiet = False
    ntfy.add("t", b"hello")
    assert client.next() == ("t", "hello")


def test_after_a_sleep_it_connects_anew_at_once(
    ntfy: FakeNtfy, client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(relay_module, "RETRY_SECONDS", (60.0,))
    client.relay.start(["t"])
    ntfy.until(lambda: client.relay.connected)
    client.relay.wake()
    ntfy.until(lambda: len(ntfy.streams) == 2 and client.relay.connected)
    ntfy.refuse = [500]
    client.relay.publish("out", "x")
    ntfy.until(lambda: client.relay.problem)
    client.relay.wake()  # also what waits to be sent does not wait longer
    ntfy.until(lambda: client.sent == 1)


def test_the_way_back_of_the_network_ends_the_wait(
    ntfy: FakeNtfy, client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(relay_module, "RETRY_SECONDS", (60.0,))
    network = iter([False, False, True])
    monkeypatch.setattr(relay_module, "_has_network", lambda: next(network, True))
    monkeypatch.setattr(relay_module, "NETWORK_LOOK_SECONDS", 0.02)
    ntfy.stop()
    client.relay.start(["t"])
    ntfy.until(lambda: client.relay.problem)
    ntfy.start()
    ntfy.until(lambda: ntfy.on("t"))


def test_long_messages_are_fetched_only_from_the_relay(
    ntfy: FakeNtfy, client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.relay.start(["t"])
    ntfy.until(lambda: ntfy.on("t"))
    ntfy.add("t", b"x" * 5000)
    assert client.next() == ("t", "x" * 5000)
    elsewhere = FakeNtfy()
    event = elsewhere.add("t", b"y" * 5000)
    with ntfy.changed:
        ntfy.messages.append(event)  # its address is another server's
    ntfy.add("t", b"z" * 5000)
    del ntfy.files[ntfy.messages[-1]["id"]]  # gone
    monkeypatch.setattr(relay_module, "MAX_ATTACHMENT", 6000)
    ntfy.add("t", b"w" * 6001)
    ntfy.add("t", b"after")
    assert client.next() == ("t", "after")
    elsewhere.stop()
    client.relay.publish("out", "v" * 5000)
    ntfy.until(lambda: client.sent == 1)
    assert ntfy.body(ntfy.messages[-1]) == "v" * 5000


def test_messages_leave_in_order_without_a_title(ntfy: FakeNtfy, client: Client) -> None:
    client.relay.start(["t"])
    for n in range(20):
        client.relay.publish("out", str(n))
    ntfy.until(lambda: client.sent == 20)
    assert [m["message"] for m in ntfy.messages] == [str(n) for n in range(20)]
    headers = {name.lower(): value for name, value in ntfy.posts[0][2].items()}
    assert headers["firebase"] == "no"
    assert not {"title", "x-title", "tags", "x-tags"} & set(headers)


def test_a_message_whose_answer_is_lost_counts(ntfy: FakeNtfy, client: Client) -> None:
    client.relay.start(["in"])
    ntfy.lose_answers = 1
    client.relay.publish("out", "live", live=True)  # the relay has it, DevFlow cannot know
    ntfy.until(lambda: client.missed == 1)
    assert client.sent == len(ntfy.messages) == 1
    ntfy.lose_answers = 1
    client.relay.publish("out", "kept")  # comes twice, which the phone sees by its number
    ntfy.until(lambda: client.sent == 3)
    assert [m["message"] for m in ntfy.messages] == ["live", "kept", "kept"]


def test_a_fault_while_counting_does_not_end_the_messages(ntfy: FakeNtfy) -> None:
    def full() -> None:
        raise PermissionError("a virus scanner has the file open")

    relay = Relay(ntfy.url, receive=lambda *_: None, sent=full, missed=lambda: None)
    relay.start(["in"])
    try:
        relay.publish("out", "one")
        relay.publish("out", "two")
        ntfy.until(lambda: len(ntfy.messages) == 2, 5)
    finally:
        relay.stop()


def test_the_limit_is_said_and_not_run_against(
    ntfy: FakeNtfy, client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(relay_module, "LIMIT_SECONDS", (0.3, 60.0))
    client.relay.start(["t"])
    ntfy.refuse = [429, 429]
    client.relay.publish("out", "an answer")
    client.relay.publish("out", "an update", live=True)
    ntfy.until(lambda: len(ntfy.posts) == 2)
    problem = client.relay.problem
    assert problem and problem.kind == "limit"
    # A little less than 0.3: a clock step of Windows is 16 ms.
    assert ntfy.posts[1][0] - ntfy.posts[0][0] >= 0.25
    time.sleep(0.1)
    assert len(ntfy.posts) == 2 and client.relay.waiting()
    client.relay.wake()
    ntfy.until(lambda: client.sent == 2)
    # A live message is worth sending now or never.
    ntfy.refuse = [500]
    client.relay.publish("out", "too late", live=True)
    ntfy.until(lambda: client.missed == 1)
    # What the relay will never take is not tried again.
    ntfy.refuse = [413]
    client.relay.publish("out", "too big")
    client.relay.publish("out", "next")
    ntfy.until(lambda: client.sent == 3)
    assert [m["message"] for m in ntfy.messages] == ["an answer", "an update", "next"]
    assert client.relay.problem is None


def test_what_waits_too_long_is_dropped_from_the_queue(
    ntfy: FakeNtfy, client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(relay_module, "MAX_WAITING", 3)
    for n in range(5):
        client.relay.publish("out", str(n))  # nothing is sent before the start
    client.relay.start(["t"])
    ntfy.until(lambda: client.sent == 3)
    assert [m["message"] for m in ntfy.messages] == ["0", "3", "4"]


def test_it_goes_through_the_systems_proxy(ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("no_proxy", "NO_PROXY", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("http_proxy", ntfy.url)
    client = Client("http://relay.invalid")
    client.relay.start(["t"])
    ntfy.until(lambda: ntfy.on("t"))
    ntfy.add("t", b"hello")
    assert client.next() == ("t", "hello")
    client.relay.publish("out", "back")
    ntfy.until(lambda: client.sent == 1)
    client.relay.stop()
    assert ntfy.hosts == {"relay.invalid"}
