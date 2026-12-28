"""The phone link end to end: DevFlow's app, a small ntfy server, and a phone made from
docs/mobile-protocol.md."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import ActionCategory, TaskState
from devflow.errors import NotFoundError
from devflow.mobile import actions, relay, service, work
from devflow.mobile.service import MobileService
from devflow.web import phone as phone_api
from devflow.web.app import create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude
from tests.fakes import fake_phone
from tests.fakes.fake_ntfy import FakeNtfy
from tests.fakes.fake_phone import FakePhone
from tests.integration.test_app_connections import _Client
from tests.integration.test_chat_plan import ASKING
from tests.integration.test_inline_approvals import _ask, _reply, _tools
from tests.integration.test_interpreter import _fixture as brief_fixture
from tests.integration.test_live_work import PNG, _capture, _lines, _stream
from tests.integration.test_web import H, _ctx

DONE = "outcome_schema_success.jsonl"


@pytest.fixture(autouse=True)
def _quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "POLL_SECONDS", 0.02)
    monkeypatch.setattr(service, "OTHER_SECONDS", 0.05)
    monkeypatch.setattr(service, "QUIET_SECONDS", 0.15)
    monkeypatch.setattr(service, "UPDATE_SECONDS", 0.03)
    monkeypatch.setattr(relay, "RETRY_SECONDS", (0.05,))


@pytest.fixture
def ntfy() -> Iterator[FakeNtfy]:
    fake = FakeNtfy()
    yield fake
    if fake.running:
        fake.stop()


class DevFlow:
    """A running DevFlow with its page's API."""

    def __init__(self, home: Path, claude: FakeClaude, relay_url: str, fixture: str, **kw: str):
        self.ctx: AppContext = _ctx(home, claude, fixture, **kw)
        self.ctx.settings.mobile.relay = relay_url
        self.app = create_app(self.ctx, allowed_hosts={"testserver"}, runs=RunManager())
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.running = True

    @property
    def mobile(self) -> MobileService:
        found = self.app.state.mobile
        assert isinstance(found, MobileService)
        return found

    def stop(self) -> None:
        if self.running:
            self.running = False
            self.client.__exit__(None, None, None)

    def call(self, method: str, path: str = "", expect: int | None = None, **body: Any) -> Any:
        r = self.client.request(method, f"/api/mobile{path}", headers=H, json=body or None)
        assert r.status_code == expect if expect else r.status_code < 300, r.text
        return r.json() if r.content else None

    def state(self) -> dict[str, Any]:
        return dict(self.call("GET"))

    def code(self) -> str:
        return str(self.call("POST", "/pairing")["code"])


Start = Callable[..., DevFlow]


@pytest.fixture
def start(home: Path, fake_claude: FakeClaude, ntfy: FakeNtfy) -> Iterator[Start]:
    made: list[DevFlow] = []

    def make(fixture: str = DONE, **kw: str) -> DevFlow:
        made.append(DevFlow(home, fake_claude, ntfy.url, fixture, **kw))
        return made[-1]

    yield make
    for devflow in made:
        devflow.stop()
    assert not [t.name for t in threading.enumerate() if t.name.startswith("devflow-phone")]


def _paired(devflow: DevFlow, ntfy: FakeNtfy, name: str = "Galaxy S24 Ultra") -> FakePhone:
    phone = FakePhone(ntfy, name)
    phone.pair(devflow.code())
    ntfy.until(lambda: ntfy.on(phone.up))
    return phone


def _wait_state(ntfy: FakeNtfy, ctx: AppContext, task_id: str, state: TaskState) -> None:
    ntfy.until(lambda: ctx.tasks.get(task_id).state == state)


# --- pairing ----------------------------------------------------------------------------


def test_nothing_runs_without_a_phone(start: Start, ntfy: FakeNtfy, home: Path) -> None:
    devflow = start()
    state = devflow.state()
    assert state["connection"] == "off" and state["devices"] == [] and state["pairing"] is None
    assert not [t for t in threading.enumerate() if t.name.startswith("devflow-phone")]
    assert not (home / "mobile").exists() and ntfy.streams == []


def test_pairing_with_the_qr_code_works_once(
    start: Start, ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch
) -> None:
    links: list[str] = []
    draw = phone_api.qr_svg
    monkeypatch.setattr(phone_api, "qr_svg", lambda text: links.append(text) or draw(text))
    devflow = start()
    shown = devflow.call("POST", "/pairing")
    assert re.fullmatch(r"([0-9A-HJKMNP-TV-Z]{4} ){4}[0-9A-HJKMNP-TV-Z]{4}", shown["code"])
    assert "<svg" in shown["qr"] and 290 <= shown["seconds_left"] <= 300
    assert devflow.state()["pairing"]["state"] == "waiting"

    phone = FakePhone(ntfy)
    paired = phone.pair(links[0])
    assert paired["permissions"] == {"submit": True, "approve": True} and paired["host"]
    state = devflow.state()
    assert state["pairing"] == {
        "state": "paired",
        "seconds_left": 0,
        "device_id": paired["device_id"],
    }
    assert [(d["id"], d["name"]) for d in state["devices"]] == [
        (paired["device_id"], "Galaxy S24 Ultra")
    ]
    ntfy.until(lambda: devflow.state()["connection"] == "connected")

    second = FakePhone(ntfy, "Someone else")
    second.send_pair(links[0])  # the same code again
    assert phone.data("hello")["host"] == paired["host"]  # so the second was seen before
    assert len(devflow.state()["devices"]) == 1 and second.read() == []


def test_a_code_dies_after_five_minutes_or_with_the_next_one(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    old, new = devflow.code(), devflow.code()
    late = FakePhone(ntfy, "late")
    late.send_pair(old)
    phone = FakePhone(ntfy)
    phone.pair(new)
    assert [d["name"] for d in devflow.state()["devices"]] == ["Galaxy S24 Ultra"]

    code = devflow.code()
    assert devflow.mobile.pairing
    devflow.mobile.pairing.until = time.monotonic()
    ntfy.until(lambda: devflow.state()["pairing"]["state"] == "expired")
    late.send_pair(code)
    phone.data("hello")
    assert len(devflow.state()["devices"]) == 1

    code = devflow.code()
    devflow.call("DELETE", "/pairing")
    assert devflow.state()["pairing"] is None
    late.send_pair(code)
    phone.data("hello")
    assert len(devflow.state()["devices"]) == 1 and late.read() == []


def test_five_bad_envelopes_end_a_pairing(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    code = devflow.code()
    guesser = FakePhone(ntfy, "guesser")
    topic = "dfp" + fake_phone.hkdf(code.replace(" ", "").encode(), "pair-topic", 16).hex()
    for _ in range(4):
        guesser.post(topic, fake_phone.seal(bytes(32), topic, guesser.message("pair")))
    assert devflow.mobile.pairing
    ntfy.until(lambda: devflow.mobile.pairing.bad == 4)  # type: ignore[union-attr]
    assert devflow.state()["pairing"]["state"] == "waiting"
    guesser.send_pair(code, device_key="dG9vIHNob3J0")  # the right code, but no key
    ntfy.until(lambda: devflow.state()["pairing"]["state"] == "locked")
    guesser.send_pair(code)
    ntfy.until(lambda: devflow.mobile._thread is None)  # nobody to listen to any more
    assert devflow.state()["devices"] == [] and guesser.read() == []


# --- what a phone may do -------------------------------------------------------------------


def test_replays_and_old_messages_are_refused(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    first = phone.message("hello")
    envelope = fake_phone.seal(phone.up_key, phone.up, first)
    phone.post(phone.up, envelope)
    phone.wait("reply", re=first["id"])
    phone.post(phone.up, envelope)  # recorded and sent again
    phone.post(phone.up, fake_phone.seal(bytes(32), phone.up, phone.message("hello")))
    phone.post(phone.up, "1.nonsense")

    for minutes in (-11, 11):
        wrong = phone.message("send", text="too late")
        wrong["t"] += minutes * 60_000
        phone.post(phone.up, fake_phone.seal(phone.up_key, phone.up, wrong))
        reply = phone.wait("reply", re=wrong["id"])
        assert reply["ok"] is False and reply["code"] == "expired" and reply["error"]
    # Its clock is right again: an earlier counter from the future must not lock it out.
    assert phone.data("hello")["conversations"] == []
    assert phone.got("reply") == []  # nothing for the replay and the two unreadable ones
    phone.send("dance")  # a type of a later version
    phone.data("bye")
    assert phone.got("reply") == []


def test_replays_are_refused_after_a_restart(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    message = phone.message("send", text="only once")
    envelope = fake_phone.seal(phone.up_key, phone.up, message)
    phone.post(phone.up, envelope)
    assert phone.wait("reply", re=message["id"])["ok"]
    ntfy.until(lambda: phone.got("notify"))
    devflow.stop()
    again = start()
    ntfy.until(lambda: again.state()["connection"] == "connected")
    phone.post(phone.up, envelope)
    assert len(phone.data("hello")["conversations"]) == 1
    assert phone.got("reply") == []


def test_permissions_and_removal(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    other = _paired(devflow, ntfy, "Tablet")
    device_id = devflow.state()["devices"][0]["id"]
    approval = devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="x", description="y"
    )
    changed = devflow.call(
        "PATCH", f"/devices/{device_id}", name=" My  phone ", submit=False, approve=False
    )
    assert changed["name"] == "My phone"
    assert changed["permissions"] == {"submit": False, "approve": False}
    for request in (
        {"kind": "send", "text": "x"},
        {"kind": "cancel", "task_id": "task_1"},
        {"kind": "decide", "approval_id": approval.id, "approve": True},
    ):
        reply = phone.ask(**request)
        assert (reply["ok"], reply["code"]) == (False, "not_allowed"), request
    seen = phone.data("hello")
    assert seen["permissions"] == {"submit": False, "approve": False}
    assert devflow.ctx.approvals.get(approval.id).state == "pending" and not seen["conversations"]
    devflow.call("PATCH", f"/devices/{device_id}", approve=True)
    assert phone.data("decide", approval_id=approval.id, approve=False) == {}
    assert devflow.ctx.approvals.get(approval.id).decided_by == "My phone"

    devflow.call("DELETE", f"/devices/{device_id}")
    phone.wait("revoked")
    phone.send("hello")
    assert other.data("hello")["host"]  # the relay handed over the other's message before
    assert phone.got("reply") == []
    assert [d["name"] for d in devflow.state()["devices"]] == ["Tablet"]
    devflow.call("DELETE", f"/devices/{device_id}", expect=404)
    devflow.call("PATCH", "/devices/nope", expect=404, approve=True)

    assert other.data("unpair") == {}
    ntfy.until(lambda: devflow.state()["devices"] == [])
    ntfy.until(lambda: devflow.state()["connection"] == "off" and ntfy.open_streams == 0)


def test_too_many_requests_are_ignored(
    start: Start, ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch
) -> None:
    devflow = start()
    phone, other = _paired(devflow, ntfy), _paired(devflow, ntfy, "Tablet")
    monkeypatch.setattr(service, "REQUESTS_PER_MINUTE", 3)
    for _ in range(3):
        phone.data("bye")
    phone.send("bye")
    other.data("bye")  # each phone has its own limit
    assert phone.got("reply") == []


# --- requests ---------------------------------------------------------------------------


def test_a_request_from_the_phone_runs_and_shows_its_answer(
    start: Start, ntfy: FakeNtfy, tmp_path: Path
) -> None:
    devflow = start()
    project = devflow.client.post(
        "/api/projects", json={"name": "obby", "path": str(tmp_path)}, headers=H
    ).json()
    phone = _paired(devflow, ntfy)
    assert phone.data("hello")["projects"] == [{"id": project["id"], "name": "obby"}]
    sent = phone.data("send", text="Reply with ok", project_id=project["id"], model="haiku")
    assert sent["delivery"] == "started"
    done = phone.wait("notify")
    assert done["kind"] == "all_done" and done["title"] == "Reply with ok" and done["text"]
    assert (done["task_id"], done["conversation_id"]) == (sent["task_id"], sent["conversation_id"])
    assert "approval_id" not in done

    opened = phone.data("open", conversation_id=sent["conversation_id"])
    assert opened["conversation"]["project"] == "obby" and opened["queued"] == 0
    assert opened["conversation"]["busy"] is False
    question, answer = opened["messages"]
    assert (question["role"], question["text"]) == ("user", "Reply with ok")
    assert (answer["role"], answer["state"]) == ("assistant", "completed")
    assert answer["text"] and answer["images"] == [] and answer["at"].startswith("20")

    # The phone watches this conversation now, so the next answer comes by itself.
    again = phone.data("send", text="And again", conversation_id=sent["conversation_id"])
    assert again["conversation_id"] == sent["conversation_id"]
    message = phone.wait("message")
    assert message["message"]["text"] == "And again"
    message = phone.wait("message")
    assert message["conversation_id"] == sent["conversation_id"]
    assert message["message"]["role"] == "assistant"
    phone.wait("notify", kind="all_done")


def test_wrong_requests_say_why_and_leave_nothing(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    for kind, fields, code in [
        ("send", {}, "invalid"),
        ("send", {"text": ""}, "invalid"),
        ("send", {"text": "x", "delivery": "yesterday"}, "invalid"),
        ("send", {"text": "x", "permission_mode": "bypassPermissions"}, "invalid"),
        ("send", {"text": "x", "conversation_id": "conv_nope"}, "not_found"),
        ("send", {"text": "x", "project_id": "nope"}, "not_found"),
        ("open", {"conversation_id": "conv_nope"}, "not_found"),
        ("decide", {"approval_id": "apr_nope", "approve": True}, "not_found"),
        ("decide", {"approval_id": "apr_nope"}, "invalid"),
        ("cancel", {"task_id": "task_nope"}, "not_found"),
        ("image", {"image_id": "nope"}, "not_found"),
    ]:
        reply = phone.ask(kind, **fields)
        assert (reply["ok"], reply["code"]) == (False, code), (kind, fields, reply)
        assert reply["error"]
    assert phone.data("hello")["conversations"] == []


def test_a_new_conversation_is_taken_back_when_its_request_cannot_start(
    start: Start, ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch
) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)

    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise NotFoundError("no such model")

    monkeypatch.setattr(actions, "send", refuse)
    assert phone.ask("send", text="x")["code"] == "not_found"

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(actions, "send", broken)
    reply = phone.ask("send", text="x")
    assert reply["code"] == "failed" and "secret" not in reply["error"]
    assert phone.data("hello")["conversations"] == []


def test_only_known_things_of_a_request_reach_devflow(
    start: Start, ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch
) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    seen: dict[str, Any] = {}

    def send(turns: Any, conversation_id: str, text: str, **options: Any) -> tuple[str, str]:
        seen.update(options, text=text)
        return "task_1", "live"

    monkeypatch.setattr(actions, "send", send)
    sent = phone.data(
        "send",
        text="go on",
        delivery="live",
        permission_mode="acceptEdits",
        model="opus",
        runtime="other",
        effort="max",
        limit_windows=2,
        skills=False,
    )
    assert sent["delivery"] == "live"
    assert seen == {
        "text": "go on",
        "model": "opus",
        "permission_mode": "acceptEdits",
        "live": True,
        "effort": "max",
        "limit_windows": 2,
    }


def test_images(start: Start, ntfy: FakeNtfy, tmp_path: Path) -> None:
    stream = _stream(tmp_path, "capture.jsonl", _lines(extra=[_capture(PNG)]))
    devflow = start(stream)
    phone = _paired(devflow, ntfy)
    sent = phone.data("send", text="take a picture")
    phone.wait("notify")
    question, answer = phone.data("open", conversation_id=sent["conversation_id"])["messages"]
    (kept,) = devflow.ctx.images.for_task(sent["task_id"])
    assert question["images"] == [] and answer["images"] == [f"{sent['task_id']}/{kept.id}"]
    got = phone.data("image", image_id=answer["images"][0])
    assert got["media_type"] == "image/png"
    assert fake_phone.base64.b64decode(got["data"]) == PNG
    # The id of an image alone, or with another task, gives nothing.
    assert phone.ask("image", image_id=kept.id)["code"] == "not_found"
    assert phone.ask("image", image_id=f"task_x/{kept.id}")["code"] == "not_found"
    picture = devflow.ctx.images.path_of(kept)
    picture.write_bytes(bytes(service.MAX_IMAGE_BYTES + 1))
    reply = phone.ask("image", image_id=answer["images"][0])
    assert reply["code"] == "invalid" and "1 MB" in reply["error"]
    picture.unlink()
    assert phone.ask("image", image_id=answer["images"][0])["code"] == "not_found"


def test_a_message_from_the_phone_reaches_running_work(
    start: Start, ntfy: FakeNtfy, tmp_path: Path, fake_claude: FakeClaude
) -> None:
    gate = tmp_path / "gate"
    devflow = start(FAKE_CLAUDE_GATE=str(gate))
    phone = _paired(devflow, ntfy)
    first = phone.data("send", text="build a door", permission_mode="acceptEdits")
    ntfy.until(lambda: bool(fake_claude.calls()))
    where = {"conversation_id": first["conversation_id"]}
    live = phone.data("send", text="make it blue", delivery="live", **where)
    assert (live["delivery"], live["task_id"]) == ("live", first["task_id"])

    def read() -> bool:
        kinds = [e.kind for e in devflow.ctx.tasks.events(first["task_id"])]
        return "runtime.message_read" in kinds

    ntfy.until(read)
    gate.write_text("go")
    assert phone.wait("notify")["kind"] == "all_done"
    argv = fake_claude.calls()[0]["argv"]
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"  # type: ignore[attr-defined]


def test_a_late_request_for_work_is_refused(start: Start, ntfy: FakeNtfy) -> None:
    phone = _paired(start(), ntfy)
    late = int((time.time() - 180) * 1000)
    assert phone.ask("send", text="build it", t=late)["code"] == "expired"
    assert phone.ask("hello", t=late)["ok"] is True


def test_queue_cancel_and_one_all_done(start: Start, ntfy: FakeNtfy, tmp_path: Path) -> None:
    gate = tmp_path / "gate"
    devflow = start(FAKE_CLAUDE_GATE=str(gate))
    phone = _paired(devflow, ntfy)
    first = phone.data("send", text="first")
    conversation = first["conversation_id"]
    second = phone.data("send", text="second", conversation_id=conversation)
    third = phone.data("send", text="third", conversation_id=conversation)
    assert (second["delivery"], third["delivery"]) == ("queued", "queued")
    seen = phone.data("hello")
    assert [(r["task_id"], r["title"]) for r in seen["running"]] == [(first["task_id"], "first")]
    assert seen["conversations"][0]["busy"] is True
    assert phone.data("open", conversation_id=conversation)["queued"] == 2
    assert phone.data("cancel", task_id=third["task_id"]) == {}
    gate.write_text("go")
    done = phone.wait("notify")
    assert (done["kind"], done["task_id"]) == ("all_done", second["task_id"])
    # Nothing else happened in the meantime, and nothing comes after it.
    quiet = time.monotonic() + 3 * service.QUIET_SECONDS
    ntfy.until(lambda: time.monotonic() > quiet)
    assert phone.got("notify") == []
    assert phone.ask("cancel", task_id=first["task_id"])["code"] == "conflict"


def test_a_task_the_user_cancelled_is_no_news(start: Start, ntfy: FakeNtfy, tmp_path: Path) -> None:
    devflow = start(FAKE_CLAUDE_GATE=str(tmp_path / "never"))
    phone = _paired(devflow, ntfy)
    sent = phone.data("send", text="long")
    ntfy.until(lambda: devflow.ctx.tasks.has_event(sent["task_id"], "session.started"))
    assert phone.data("cancel", task_id=sent["task_id"]) == {}
    _wait_state(ntfy, devflow.ctx, sent["task_id"], TaskState.CANCELLED)
    quiet = time.monotonic() + 2 * service.QUIET_SECONDS
    ntfy.until(lambda: time.monotonic() > quiet)
    assert phone.got("notify") == []


def test_a_failure_and_a_question(start: Start, ntfy: FakeNtfy, tmp_path: Path) -> None:
    asking = ",".join([brief_fixture(tmp_path, ASKING), DONE])
    devflow = start("", FAKE_CLAUDE_SEQUENCE=asking)
    phone = _paired(devflow, ntfy)
    conversation = devflow.client.post("/api/conversations", json={}, headers=H).json()["id"]
    r = devflow.client.post(
        f"/api/conversations/{conversation}/messages",
        json={"text": "make a dog", "plan": True},
        headers=H,
    )
    task_id = r.json()["task"]["id"]
    asked = phone.wait("notify")
    assert (asked["kind"], asked["text"]) == ("question", "Which dog breed?")
    assert (asked["title"], asked["conversation_id"]) == ("make a dog", conversation)
    ntfy.until(lambda: devflow.app.state.turns.runs.active() == [])
    question = phone.data("hello")["questions"][0]
    assert (question["task_id"], question["text"]) == (task_id, "Which dog breed?")

    task = devflow.ctx.tasks.submit("Build it")
    devflow.ctx.tasks.transition(task.id, TaskState.FAILED, reason="the disk is full")
    failed = phone.wait("notify")
    assert (failed["kind"], failed["title"]) == ("failed", "Build it")
    assert (failed["text"], failed["task_id"]) == ("the disk is full", task.id)


# --- approvals -----------------------------------------------------------------------------


def test_an_approval_answered_on_the_phone_reaches_the_waiting_task(
    start: Start, ntfy: FakeNtfy
) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    task = devflow.ctx.tasks.submit("clean up")
    claude = _Client(_tools(devflow.ctx, task.id))
    _ask(claude, 1, "Bash", command="rm -rf build")
    asked = phone.wait("notify")
    assert (asked["kind"], asked["title"], asked["task_id"]) == ("approval", "clean up", task.id)
    assert "rm -rf build" in asked["text"]
    card = phone.data("hello")["approvals"][0]
    assert (card["id"], card["title"]) == (asked["approval_id"], "clean up")
    assert card["description"] == "command: rm -rf build" and card["remember"]
    assert "cut" not in card
    assert phone.data("decide", approval_id=card["id"], approve=True, for_task=True) == {}
    assert _reply(claude.answer(1)) == {"behavior": "allow"}
    assert phone.wait("resolved")["approval_id"] == card["id"]
    decided = devflow.ctx.approvals.get(card["id"])
    assert (decided.decided_by, decided.channel) == ("Galaxy S24 Ultra", "phone")
    again = phone.ask("decide", approval_id=card["id"], approve=False)
    assert again["code"] == "conflict"

    _ask(claude, 2, "Bash", command="rm -rf /")
    asked = phone.wait("notify")
    phone.data("decide", approval_id=asked["approval_id"], approve=False)
    assert _reply(claude.answer(2))["behavior"] == "deny"
    phone.wait("resolved", approval_id=asked["approval_id"])

    # Answered on the PC, or ended with its task: the phone takes the notification away.
    _ask(claude, 3, "WebFetch", url="https://example.com")
    asked = phone.wait("notify")
    devflow.client.post(
        f"/api/approvals/{asked['approval_id']}/decision", json={"approve": True}, headers=H
    )
    claude.answer(3)
    phone.wait("resolved", approval_id=asked["approval_id"])
    _ask(claude, 4, "WebFetch", url="https://example.org")
    asked = phone.wait("notify")
    claude.stdin.close()
    claude.thread.join(5)
    phone.wait("resolved", approval_id=asked["approval_id"])


def test_a_paused_task_goes_on_after_the_answer(start: Start, ntfy: FakeNtfy) -> None:
    fixtures = "permission_denied.jsonl,resume_approved.jsonl"
    from tests.conftest import CLAUDE_FIXTURES

    sequence = ",".join(str(CLAUDE_FIXTURES / name) for name in fixtures.split(","))
    devflow = start("", FAKE_CLAUDE_SEQUENCE=sequence)
    phone = _paired(devflow, ntfy)
    sent = phone.data("send", text="print 41+1")
    asked = phone.wait("notify")
    assert (asked["kind"], asked["task_id"]) == ("approval", sent["task_id"])
    ntfy.until(lambda: devflow.app.state.turns.runs.active() == [])
    phone.data("decide", approval_id=asked["approval_id"], approve=True)
    phone.wait("resolved")
    done = phone.wait("notify")
    assert (done["kind"], done["text"]) == ("all_done", "The command printed `42`.")


def test_what_the_phone_cannot_show_in_full_it_cannot_allow(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    long = devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="Bash", description="x" * 4001
    )
    asked = phone.wait("notify")
    assert asked["cut"] is True
    card = phone.data("hello")["approvals"][0]
    assert card["cut"] is True and len(card["description"]) == 4000
    assert phone.ask("decide", approval_id=long.id, approve=True)["code"] == "not_allowed"
    assert devflow.ctx.approvals.get(long.id).state == "pending"
    phone.data("decide", approval_id=long.id, approve=False)
    assert devflow.ctx.approvals.get(long.id).state == "denied"


# --- what comes by itself --------------------------------------------------------------------


def test_nothing_old_is_told_at_the_start(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    phone.data("send", text="done before")
    phone.wait("notify", kind="all_done")
    devflow.stop()
    task = devflow.ctx.tasks.submit("failed while the link was off")
    devflow.ctx.tasks.transition(task.id, TaskState.FAILED, reason="x")
    old = devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="old", description="old"
    )
    again = start()
    new = again.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="new", description="new"
    )
    ntfy.until(lambda: phone.got("notify") or again.state()["connection"] == "connected")
    again.ctx.approvals.decide(old.id, approve=False)
    phone.wait("resolved", approval_id=old.id)
    # The new one may have come before the start of the link; then it is in the snapshot.
    assert all(n["approval_id"] == new.id for n in phone.got("notify"))
    assert new.id in [a["id"] for a in phone.data("hello")["approvals"]]


def test_updates_come_while_the_phone_watches(
    start: Start, ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch
) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    phone.data("hello")
    first = devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="a", description="a"
    )
    update = phone.wait("update")
    assert set(update) == {"id", "n", "t", "type", "approvals"}
    assert [a["id"] for a in update["approvals"]] == [first.id]
    phone.data("bye")
    phone.inbox.clear()
    devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="b", description="b"
    )
    phone.wait("notify")
    phone.data("bye")
    assert phone.got("update") == []

    # After five minutes without a new hello it counts as gone.
    phone.data("hello")
    device_id = devflow.state()["devices"][0]["id"]
    devflow.mobile._watches[device_id].until = 0
    ntfy.until(lambda: device_id not in devflow.mobile._watches)

    # The last messages of the day are for what matters.
    phone.data("hello")
    monkeypatch.setattr(service, "KEPT_MESSAGES", service.DAILY_MESSAGES)
    devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="c", description="c"
    )
    phone.wait("notify")
    phone.data("bye")
    assert phone.got("update") == []

    def down() -> int:
        return sum(m["topic"] == phone.down for m in ntfy.messages)

    ntfy.until(lambda: devflow.state()["used_today"] == down())
    assert devflow.state()["daily_limit"] == 250


def test_the_details_of_the_work_come_while_it_happens(
    start: Start, ntfy: FakeNtfy, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "WORK_SECONDS", ((0, 0.1),))
    gate = tmp_path / "gate"
    devflow = start(FAKE_CLAUDE_GATE=str(gate), FAKE_CLAUDE_GATE_AT="result")
    phone = _paired(devflow, ntfy)
    sent = phone.data("send", text="build a door", effort="low")
    _wait_state(ntfy, devflow.ctx, sent["task_id"], TaskState.EXECUTING)
    first = phone.data("work", task_id=sent["task_id"])
    assert first["live"] and first["task"]["title"] and not first["task"]["done"]
    assert first["task"]["effort"] == "low"
    say = devflow.ctx.tasks.add_event
    say(sent["task_id"], "runtime.tool_use", {"name": "Bash", "input": {"command": "ls " * 99}})
    say(sent["task_id"], "context.built", {"chars": 5})  # nobody needs it on a phone
    told = phone.wait("work")
    (step,) = [s for s in told["steps"] if s.get("detail", "").startswith("ls ls")]
    assert "context.built" not in [s["k"] for s in told["steps"]]
    assert step["k"] == "tool" and len(step["detail"]) <= 160
    assert told["last"] > first["last"]
    assert told["task"]["actions"] > first["task"]["actions"]
    phone.data("work")  # closed: nothing more
    phone.inbox.clear()
    say(sent["task_id"], "runtime.text", {"text": "Half of it stands."})
    gate.write_text("")
    phone.wait("notify")
    assert phone.got("work") == []
    # Later the same details can be read again, from where the phone stopped.
    after = phone.data("work", task_id=sent["task_id"], after=told["last"])
    assert "Half of it stands." in [s.get("text") for s in after["steps"]]
    assert after["task"]["done"]
    assert phone.ask("work", task_id="task_x")["code"] == "not_found"


def test_the_choice_is_shown_before_claude_starts(start: Start) -> None:
    ctx = start().ctx
    task = ctx.tasks.submit("build a door", model="opus", effort="low")
    with ctx.db.read() as conn:
        shown = work.head(ctx, conn, task.id)
    assert (shown["model"], shown["effort"]) == ("opus", "low")


def test_a_step_written_while_the_details_are_read_is_not_lost(
    start: Start, ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch
) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    task_id = phone.data("send", text="build a door")["task_id"]
    _wait_state(ntfy, devflow.ctx, task_id, TaskState.COMPLETED)
    read = work.steps

    def slow(*given: Any) -> Any:
        found = read(*given)
        monkeypatch.setattr(work, "steps", read)
        devflow.ctx.tasks.add_event(task_id, "runtime.text", {"text": "In between."})
        return found

    monkeypatch.setattr(work, "steps", slow)
    first = work.opened(devflow.ctx, task_id)
    then = work.opened(devflow.ctx, task_id, first["last"])
    told = [s.get("text") for s in (*first["steps"], *then["steps"])]
    assert "In between." in told


def test_the_link_comes_back_with_the_relay(start: Start, ntfy: FakeNtfy) -> None:
    devflow = start()
    phone = _paired(devflow, ntfy)
    ntfy.until(lambda: devflow.state()["connection"] == "connected")
    ntfy.stop()
    ntfy.until(lambda: devflow.state()["connection"] == "problem")
    assert devflow.state()["problem"]["kind"] == "network"
    approval = devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="a", description="a"
    )
    ntfy.start()
    assert phone.wait("notify")["approval_id"] == approval.id
    assert phone.data("hello")["approvals"][0]["id"] == approval.id
    ntfy.until(lambda: devflow.state()["connection"] == "connected")


def test_the_limit_of_the_relay_is_shown(
    start: Start, ntfy: FakeNtfy, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(relay, "LIMIT_SECONDS", (60.0,))
    devflow = start()
    _paired(devflow, ntfy)
    ntfy.refuse_all = 429
    devflow.ctx.approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION, target="a", description="a"
    )
    ntfy.until(lambda: devflow.state()["connection"] == "problem")
    assert devflow.state()["problem"]["kind"] == "limit"


def test_two_devflows_on_one_home_do_not_both_answer(start: Start, ntfy: FakeNtfy) -> None:
    first = start()
    phone = _paired(first, ntfy)
    second = start()
    ntfy.until(lambda: second.state()["connection"] == "other")
    phone.data("hello")
    assert phone.got("reply") == [] and ntfy.open_streams == 1
    device_id = first.state()["devices"][0]["id"]
    for method, path in (
        ("POST", "/pairing"),
        ("DELETE", f"/devices/{device_id}"),
        ("PATCH", f"/devices/{device_id}"),
    ):
        answer = second.call(method, path, expect=403, **({"name": "x"} if "PA" in method else {}))
        assert "another DevFlow" in answer["error"]
    first.stop()  # the other one takes over
    ntfy.until(lambda: second.state()["connection"] == "connected")
    assert phone.data("hello")["host"]


def test_switched_off_in_the_settings(
    home: Path, fake_claude: FakeClaude, ntfy: FakeNtfy, start: Start
) -> None:
    devflow = start()
    _paired(devflow, ntfy)
    devflow.stop()
    config = home / "config.toml"
    text = config.read_text("utf-8")
    assert "[mobile]" in text
    config.write_text(
        re.sub(r"(\[mobile\][^\[]*?)enabled = true", r"\1enabled = false", text, count=1), "utf-8"
    )
    streams = len(ntfy.streams)
    off = start()
    assert off.state()["enabled"] is False and off.state()["connection"] == "off"
    assert "switched off" in off.call("POST", "/pairing", expect=403)["error"]
    assert len(ntfy.streams) == streams


# --- secrets --------------------------------------------------------------------------------


def test_no_secret_in_logs_answers_or_the_database(
    start: Start, ntfy: FakeNtfy, home: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(
        logging.DEBUG, logger=get_logger("x").parent.name if get_logger("x").parent else None
    )
    devflow = start()
    answers: list[str] = []
    code = devflow.code()
    answers.append(json.dumps(devflow.state()))
    phone = FakePhone(ntfy)
    phone.pair(code)
    ntfy.until(lambda: ntfy.on(phone.up))
    phone.data("send", text="hello there")
    phone.wait("notify")
    ntfy.stop()
    ntfy.until(lambda: devflow.state()["connection"] == "problem")
    ntfy.start()
    phone.data("hello")
    answers.append(json.dumps(devflow.state()))
    for path in ("/api/status", "/api/events", "/api/settings", "/api/conversations"):
        answers.append(devflow.client.get(path).text)
    device_id = devflow.state()["devices"][0]["id"]
    answers.append(json.dumps(devflow.call("PATCH", f"/devices/{device_id}", approve=False)))
    devflow.stop()

    plain = code.replace(" ", "")
    topic = "dfp" + fake_phone.hkdf(plain.encode(), "pair-topic", 16).hex()
    secrets = [code, plain, topic, phone.up, phone.down, fake_phone.b64(phone.key), phone.key.hex()]
    kept = [p for p in home.rglob("*") if p.is_file() and p.name != "devices.json"]
    assert any(p.suffix == ".db" for p in kept)
    stored = b"\n".join(p.read_bytes() for p in kept).decode("latin-1")
    for secret in secrets:
        assert not any(secret in answer for answer in answers)
        assert secret not in caplog.text and secret not in stored
    # The relay saw envelopes only.
    assert "hello there" not in json.dumps(ntfy.messages)


def test_the_page_needs_its_header_like_everything_else(start: Start) -> None:
    client = start().client
    for method, path in (
        ("POST", "/pairing"),
        ("DELETE", "/pairing"),
        ("PATCH", "/devices/x"),
        ("DELETE", "/devices/x"),
    ):
        assert client.request(method, f"/api/mobile{path}").status_code == 403
    foreign = {"host": "evil.example"}
    assert client.get("/api/mobile", headers=foreign).status_code == 421
    svg = client.get("/api/mobile/app.svg")
    assert svg.headers["content-type"].startswith("image/svg+xml") and "<svg" in svg.text
    assert SimpleNamespace(**client.get("/api/mobile").json()).app_link.endswith(".apk")
