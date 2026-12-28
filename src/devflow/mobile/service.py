"""The phone link at work: pairing, answering what phones ask, telling them the news.

It runs only while there is a paired phone or a pairing is open. Requests of a phone go
through ``Turns``, like those of the page, so the same rules apply to both.
"""

from __future__ import annotations

import base64
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic import ValidationError as InvalidFields

from devflow.app_context import AppContext
from devflow.core.logging_setup import get_logger
from devflow.core.redaction import register_secret
from devflow.desktop import Lock
from devflow.domain.enums import ApprovalState, MessageRole
from devflow.domain.models import Approval
from devflow.errors import (
    DevFlowError,
    InvalidTransitionError,
    NotFoundError,
    PolicyError,
    UnsupportedOptionError,
    ValidationError,
)
from devflow.mobile import actions, crypto, snapshot, work
from devflow.mobile.devices import Device, DeviceStore
from devflow.mobile.relay import Relay
from devflow.orchestrator.limits import MAX_WINDOWS
from devflow.orchestrator.notices import latest_event_id, notices_after
from devflow.storage.deletion import delete_conversation
from devflow.storage.repositories import approvals as approvals_repo
from devflow.storage.repositories import conversations as conversations_repo
from devflow.web.turns import Turns

log = get_logger("mobile")

POLL_SECONDS = 0.5
OTHER_SECONDS = 5.0  # how often to ask whether the other DevFlow is gone
ASLEEP_SECONDS = 20.0  # a gap this long between two looks: the computer slept
PAIRING_SECONDS = 5 * 60.0
MAX_BAD_ENVELOPES = 5
MAX_AGE_MS = 10 * 60 * 1000
# A request for work that arrives late would surprise someone who gave up on it.
SEND_AGE_MS = 2 * 60 * 1000
WATCH_SECONDS = 5 * 60.0
UPDATE_SECONDS = 5.0
# How often the details of a task at work are told, by what is left of the relay's day.
WORK_SECONDS = ((130, 5.0), (80, 10.0), (0, 30.0))
ACTIVITY_SECONDS = 20.0  # when only the activity line changed: the relay's day is short
QUIET_SECONDS = 3.0  # nothing must run this long before "all done"
DAILY_MESSAGES = 250  # what ntfy.sh allows a day
KEPT_MESSAGES = 60  # of those, for notifications and answers
REQUESTS_PER_MINUTE = 100  # more than an app that works well can send
MAX_IMAGE_BYTES = 1024 * 1024

OTHER_DEVFLOW = (
    "another DevFlow on this computer answers the phones; use its Phone page, or close it"
)
CODES: list[tuple[type[DevFlowError], str]] = [
    (NotFoundError, "not_found"),
    (InvalidTransitionError, "conflict"),
    (ValidationError, "invalid"),
    (UnsupportedOptionError, "invalid"),
    (PolicyError, "not_allowed"),
]


class _Refusal(Exception):
    """Told to the phone as it is."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(text)
        self.code = code


# --- what a phone can ask ---------------------------------------------------------------


class Pair(BaseModel):
    device_key: str
    name: str = ""
    model: str = ""


class Open(BaseModel):
    conversation_id: str


class Send(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    conversation_id: str | None = None
    project_id: str | None = None
    delivery: Literal["queue", "live"] = "queue"
    model: str | None = None
    permission_mode: Literal["auto", "acceptEdits"] | None = None
    effort: str | None = None
    limit_windows: int | None = Field(default=None, ge=1, le=MAX_WINDOWS)


class Decide(BaseModel):
    approval_id: str
    approve: bool
    for_task: bool = False


class Work(BaseModel):
    task_id: str | None = None  # None: the details are closed
    after: int = Field(default=0, ge=0)


class Cancel(BaseModel):
    task_id: str


class Image(BaseModel):
    image_id: str


@dataclass
class Pairing:
    code: str = field(repr=False, default_factory=crypto.new_code)
    until: float = field(default_factory=lambda: time.monotonic() + PAIRING_SECONDS)
    state: Literal["waiting", "paired", "expired", "locked"] = "waiting"
    bad: int = 0
    device_id: str | None = None

    def __post_init__(self) -> None:
        self.channel: crypto.Channel | None = crypto.pairing_channel(self.code)
        for secret in (self.code, crypto.in_groups(self.code), self.channel.topic):
            register_secret(secret)

    def end(self, state: Literal["paired", "expired", "locked"]) -> None:
        self.state, self.code, self.channel = state, "", None

    def seconds_left(self) -> int:
        return max(0, round(self.until - time.monotonic())) if self.channel else 0


@dataclass
class Watch:
    """What a phone with its app on screen has been told last."""

    until: float
    known: dict[str, Any] = field(default_factory=dict)
    told_at: float = 0.0
    looked_at: float = 0.0
    conversation_id: str | None = None
    message_id: str | None = None
    task_id: str | None = None  # whose details are open
    step: int = 0
    work: dict[str, Any] = field(default_factory=dict)
    work_at: float = 0.0
    work_due: bool = False


class MobileService:
    def __init__(
        self,
        ctx: AppContext,
        turns: Turns,
        programs: Callable[[], dict[str, str]] = dict,
    ) -> None:
        self.ctx = ctx
        self.turns = turns
        self.programs = programs  # whether Roblox Studio and Maya are within reach
        self.enabled = ctx.settings.mobile.enabled
        self.folder = ctx.settings.home / "mobile"
        self.store = DeviceStore(self.folder / "devices.json")
        self.pairing: Pairing | None = None
        self.relay: Relay | None = None  # while this DevFlow answers the phones
        self._lock_file = Lock(self.folder / "mobile.lock")
        self._guard = threading.RLock()  # starting, stopping, pairing, the list of phones
        self._order = threading.Lock()  # messages leave in the order of their counters
        self._thread: threading.Thread | None = None
        self._stopped = threading.Event()
        self._settled = threading.Event()  # known whether this DevFlow answers
        self._watches: dict[str, Watch] = {}
        self._watching = threading.Lock()
        self._asked: dict[str, deque[float]] = {}
        self._too_old: deque[str] = deque(maxlen=200)
        # What happened up to now is no news.
        self._event = 0
        self._pending: dict[str, Approval] = {}
        self._finished: dict[str, Any] | None = None
        self._quiet_since: float | None = None
        self._last_look = time.time()
        self._requests: dict[str, Callable[[Device, dict[str, Any]], dict[str, Any]]] = {
            "hello": self._hello,
            "bye": self._bye,
            "open": self._open,
            "work": self._work,
            "send": self._send_text,
            "decide": self._decide,
            "cancel": self._cancel,
            "image": self._image,
            "unpair": lambda device, message: {},
        }

    # --- starting and stopping ------------------------------------------------------

    def start(self) -> None:
        """Begin to answer if there is someone to answer; harmless when it runs already."""
        with self._guard:
            if self._thread is not None or not self._needed():
                return
            self._stopped.clear()
            self._settled.clear()
            self._thread = threading.Thread(target=self._run, name="devflow-phone", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._guard:
            thread = self._thread
            self._stopped.set()
        if thread is not None:
            thread.join(15)

    def _needed(self) -> bool:
        waiting = self.pairing is not None and self.pairing.state == "waiting"
        return self.enabled and (waiting or bool(self.store.all()))

    def _run(self) -> None:
        while True:
            try:
                if self._own_file():
                    try:
                        self._answer()
                    finally:
                        self._lock_file.release()
                else:
                    self._settled.set()
                    self._stopped.wait(OTHER_SECONDS)
            except Exception:
                log.exception("the phone link stopped; it starts again")
                self._stopped.wait(OTHER_SECONDS)
            with self._guard:
                if self._stopped.is_set() or not self._needed():
                    self._thread = None
                    return

    def _own_file(self) -> bool:
        """One DevFlow answers the phones, also when two run on the same data."""
        self.folder.mkdir(parents=True, exist_ok=True)
        return self._lock_file.take()

    def _answer(self) -> None:
        relay = Relay(
            self.ctx.settings.mobile.relay,
            receive=self._receive,
            sent=self.store.count_message,
            missed=self._missed,
        )
        with self._guard:
            self.store.load()  # another DevFlow may have changed it
            self._start_from_now()
            self.relay = relay
            relay.start(self._topics())
            self._settled.set()
        try:
            while not self._stopped.wait(POLL_SECONDS):
                self._look()
                with self._guard:
                    self._end_pairing_when_late()
                    if not self._needed() and not relay.waiting():
                        break
            self._look()  # what the end of the running tasks changed
        finally:
            with self._guard:
                self.relay = None
                self._settled.clear()
            relay.stop()

    def _topics(self) -> list[str]:
        topics = [device.up.topic for device in self.store.all()]
        if self.pairing and self.pairing.channel:
            topics.append(self.pairing.channel.topic)
        return topics

    def _listen_anew(self) -> None:
        if self.relay and (topics := self._topics()):
            self.relay.watch(topics)

    # --- the page --------------------------------------------------------------------

    def state(self) -> dict[str, Any]:
        """For the page: no key, code or topic."""
        with self._guard:
            relay, pairing, running = self.relay, self.pairing, self._thread is not None
            other = running and relay is None and self._settled.is_set()
        problem = relay.problem if relay else None
        if not running:
            connection = "off"
        elif relay is None:
            connection = "other" if other else "connecting"
        elif problem:
            connection = "problem"
        else:
            connection = "connected" if relay.connected else "connecting"
        return {
            "enabled": self.enabled,
            "relay": self.ctx.settings.mobile.relay,
            "connection": connection,
            "problem": {"kind": problem.kind, "detail": problem.detail} if problem else None,
            "used_today": self.store.used_today(),
            "daily_limit": DAILY_MESSAGES,
            "devices": [device.public() for device in self.store.all()],
            "pairing": {
                "state": pairing.state,
                "seconds_left": pairing.seconds_left(),
                "device_id": pairing.device_id,
            }
            if pairing
            else None,
        }

    def start_pairing(self) -> Pairing:
        """A new code; an earlier one is dead from now on."""
        if not self.enabled:
            raise PolicyError("the phone link is switched off in config.toml ([mobile] enabled)")
        with self._guard:
            pairing = self.pairing = Pairing()
            self.start()
            self._listen_anew()
        self._settled.wait(5)
        with self._guard:
            if self.relay is None and self._settled.is_set():
                self.pairing = None
                raise PolicyError(OTHER_DEVFLOW)
        return pairing

    def stop_pairing(self) -> None:
        with self._guard:
            self.pairing = None
            self._listen_anew()

    def change(self, device_id: str, **changes: Any) -> Device:
        with self._mine():
            return self.store.change(device_id, **changes)

    def remove(self, device_id: str) -> None:
        with self._mine():
            device = self.store.get(device_id)
            self._tell(device, {"type": "revoked"})
            self._forget(device)

    def _forget(self, device: Device) -> None:
        with self._guard:
            self.store.remove(device.id)
            self._watches.pop(device.id, None)
            self._listen_anew()

    @contextmanager
    def _mine(self) -> Iterator[None]:
        """Only the DevFlow that answers the phones changes their list."""
        if self._thread is not None:
            self._settled.wait(5)
        with self._guard:
            if self.relay is not None:
                yield
                return
            if not self._own_file():
                raise PolicyError(OTHER_DEVFLOW)
            try:
                self.store.load()
                yield
            finally:
                self._lock_file.release()

    # --- what arrives ----------------------------------------------------------------

    def _receive(self, topic: str, envelope: str) -> None:
        pairing = self.pairing
        if pairing and pairing.channel and topic == pairing.channel.topic:
            self._pair(pairing, pairing.channel, envelope)
            return
        device = next((d for d in self.store.all() if d.up.topic == topic), None)
        if device is None:
            return
        try:
            message = device.up.open(envelope)
        except crypto.BadEnvelope:
            return
        answer = self._reply_to(device, message)
        if answer is None:
            return
        self._tell(device, {"type": "reply", "re": message["id"], **answer})
        if message["type"] == "unpair" and answer["ok"]:
            log.info("the phone %r unpaired itself", device.name)
            self._forget(device)

    def _end_pairing_when_late(self) -> None:
        if self.pairing and self.pairing.channel and self.pairing.seconds_left() == 0:
            self.pairing.end("expired")
            self._listen_anew()

    def _pair(self, pairing: Pairing, channel: crypto.Channel, envelope: str) -> None:
        with self._guard:
            self._end_pairing_when_late()
            if self.pairing is not pairing or not pairing.channel:
                return  # it ended while this was on its way
            try:
                message = channel.open(envelope)
                wanted = Pair.model_validate(message)
                key = crypto.unb64(wanted.device_key)
                if message["type"] != "pair" or len(key) != crypto.KEY_BYTES:
                    raise ValueError("not a pairing message")
            except ValueError:  # also what does not decrypt or has other fields
                pairing.bad += 1
                if pairing.bad >= MAX_BAD_ENVELOPES:
                    log.warning("the pairing code is dead after %d wrong tries", pairing.bad)
                    pairing.end("locked")
                    self._listen_anew()
                return
            pairing.end("paired")
            device = self.store.add(wanted.name, wanted.model, key)
            pairing.device_id = device.id
            self._listen_anew()
        log.info("paired the phone %r", device.name)
        self._tell(
            device,
            {
                "type": "paired",
                "device_id": device.id,
                "host": snapshot.host(),
                "permissions": device.permissions,
            },
        )

    def _reply_to(self, device: Device, message: dict[str, Any]) -> dict[str, Any] | None:
        """The answer; None for a replay, an unknown type, or one too many."""
        handle = self._requests.get(message["type"])
        if handle is None or message["n"] <= device.received or message["id"] in self._too_old:
            return None
        if self._too_many(device):
            log.warning("the phone %r asks too much; ignored", device.name)
            return None
        limit = SEND_AGE_MS if message["type"] == "send" else MAX_AGE_MS
        if abs(time.time() * 1000 - message["t"]) > limit:
            # Not counted as received: a phone whose clock was ahead must work again later.
            self._too_old.append(message["id"])
            return _refused("expired", "the request is too old, or a clock is wrong")
        if not self.store.accept(device, message["n"]):
            return None
        try:
            return {"ok": True, "data": handle(device, message)}
        except _Refusal as exc:
            return _refused(exc.code, str(exc))
        except InvalidFields as exc:
            first = exc.errors()[0]
            return _refused("invalid", f"{'.'.join(map(str, first['loc']))}: {first['msg']}")
        except DevFlowError as exc:
            code = next((code for kind, code in CODES if isinstance(exc, kind)), "failed")
            return _refused(code, str(exc))
        except Exception:
            log.exception("a request of a phone failed (%s)", message["type"])
            return _refused("failed", "DevFlow had an internal error; see its log on the PC")

    def _too_many(self, device: Device) -> bool:
        asked = self._asked.setdefault(device.id, deque())
        now = time.monotonic()
        while asked and now - asked[0] > 60:
            asked.popleft()
        asked.append(now)
        return len(asked) > REQUESTS_PER_MINUTE

    # --- requests --------------------------------------------------------------------

    def _hello(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        with self._watching:
            watch = self._watches.setdefault(device.id, Watch(0))
            watch.until = time.monotonic() + WATCH_SECONDS
            watch.known = self._snapshot(device)
            watch.told_at = watch.looked_at = time.monotonic()
            return watch.known

    def _bye(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        with self._watching:  # after the answer no update follows
            self._watches.pop(device.id, None)
        return {}

    def _open(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        wanted = Open.model_validate(message)
        with self._watching:
            data = snapshot.opened(self.ctx, wanted.conversation_id)
            watch = self._watches.setdefault(device.id, Watch(0))
            watch.until = time.monotonic() + WATCH_SECONDS
            watch.conversation_id = wanted.conversation_id
            watch.message_id = data["messages"][-1]["id"] if data["messages"] else None
            return data

    def _work(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        """The details of a task; the phone gets its next steps while it shows them."""
        wanted = Work.model_validate(message)
        with self._watching:
            watch = self._watches.setdefault(device.id, Watch(0))
            watch.until = time.monotonic() + WATCH_SECONDS
            watch.task_id, watch.work_due = wanted.task_id, False
            if wanted.task_id is None:
                return {}
            data = work.opened(self.ctx, wanted.task_id, wanted.after)
            watch.step, watch.work, watch.work_at = data["last"], data["task"], time.monotonic()
            return {**data, "live": self._live_left() > 0}

    def _live_left(self) -> int:
        """How many live messages the relay's day still has."""
        return DAILY_MESSAGES - KEPT_MESSAGES - self.store.used_today()

    def _tell_work(self, device: Device, watch: Watch, changed: bool) -> None:
        watch.work_due = watch.task_id is not None and (watch.work_due or changed)
        now, left = time.monotonic(), self._live_left()
        pace = next((seconds for least, seconds in WORK_SECONDS if left > least), 20.0)
        if not watch.work_due or not watch.task_id or now - watch.work_at < pace:
            return
        watch.work_due, watch.work_at = False, now
        data = work.opened(self.ctx, watch.task_id, watch.step)
        if data["steps"] or data["task"] != watch.work:
            watch.step, watch.work = data["last"], data["task"]
            self._tell(device, {"type": "work", "task_id": watch.task_id, **data}, live=True)

    def _send_text(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        _need(device.submit, "send requests")
        wanted = Send.model_validate(message)
        conversation_id = wanted.conversation_id
        if new := conversation_id is None:
            conversation_id = self.ctx.chat.create_conversation(project=wanted.project_id).id
        try:
            task_id, delivery = actions.send(
                self.turns,
                conversation_id,
                wanted.text,
                model=wanted.model or None,
                permission_mode=wanted.permission_mode,
                live=wanted.delivery == "live",
                effort=wanted.effort or None,
                limit_windows=wanted.limit_windows,
            )
        except Exception:
            if new:
                with suppress(DevFlowError):
                    delete_conversation(self.ctx.db, conversation_id)
            raise
        return {"conversation_id": conversation_id, "task_id": task_id, "delivery": delivery}

    def _decide(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        _need(device.approve, "answer approvals")
        wanted = Decide.model_validate(message)
        if wanted.approve and snapshot.is_cut(self.ctx.approvals.get(wanted.approval_id)):
            raise _Refusal("not_allowed", "this one is too long to show here; allow it on the PC")
        self.turns.decide(
            wanted.approval_id,
            approve=wanted.approve,
            for_task=wanted.for_task,
            resume=True,
            decided_by=device.name,
            channel="phone",
        )
        return {}

    def _cancel(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        _need(device.submit, "stop tasks")
        self.turns.cancel(Cancel.model_validate(message).task_id, f"cancelled from {device.name}")
        return {}

    def _image(self, device: Device, message: dict[str, Any]) -> dict[str, Any]:
        media_type, path = actions.image(self.ctx, Image.model_validate(message).image_id)
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise _Refusal("not_found", "the file of this image is gone") from exc
        if len(data) > MAX_IMAGE_BYTES:
            raise _Refusal("invalid", "this image is over 1 MB; look at it on the PC")
        return {"media_type": media_type, "data": base64.b64encode(data).decode()}

    # --- what is told ----------------------------------------------------------------

    def _tell(self, device: Device, message: dict[str, Any], *, live: bool = False) -> None:
        relay = self.relay
        if relay is None:
            return
        with self._order:
            head = {
                "id": secrets.token_hex(8),
                "n": self.store.next_counter(device),
                "t": int(time.time() * 1000),
            }
            relay.publish(device.down.topic, device.down.seal({**head, **message}), live=live)

    def _tell_all(self, message: dict[str, Any]) -> None:
        for device in self.store.all():
            self._tell(device, message)

    def _missed(self) -> None:
        for watch in list(self._watches.values()):
            watch.known = {}  # the next update tells everything

    def _snapshot(self, device: Device) -> dict[str, Any]:
        here = self.turns.runs.active()
        return snapshot.snapshot(self.ctx, device, here, self.programs())

    def _start_from_now(self) -> None:
        with self.ctx.db.read() as conn:
            self._event = latest_event_id(conn)
            self._pending = self._pending_now(conn)
        self._finished = self._quiet_since = None
        self._last_look = time.time()

    @staticmethod
    def _pending_now(conn: Any) -> dict[str, Approval]:
        found = approvals_repo.list_approvals(conn, state=ApprovalState.PENDING, limit=1000)
        return {approval.id: approval for approval in reversed(found)}

    def _look(self) -> None:
        """Tell the phones what happened since the last look."""
        now = time.time()
        if now - self._last_look > ASLEEP_SECONDS and self.relay:
            self.relay.wake()
        self._last_look = now
        try:
            changed = self._news()
            self._all_done()
            for device in self.store.all():
                self._live(device, changed)
        except Exception:  # a locked database: the next look tries again
            log.exception("could not look for news for the phones")

    def _news(self) -> bool:
        with self.ctx.db.read() as conn:
            if latest_event_id(conn) == self._event:
                return False
            notices, self._event = notices_after(conn, self._event)
            before, self._pending = self._pending, self._pending_now(conn)
            for approval_id, approval in self._pending.items():
                if approval_id not in before:
                    self._notify(snapshot.approval_notice(conn, approval))
        for approval_id in before:
            if approval_id not in self._pending:
                self._tell_all({"type": "resolved", "approval_id": approval_id})
        for notice in notices:
            if notice["kind"] == "completed":
                self._finished = notice
            elif notice["kind"] in ("failed", "question"):
                self._notify({**notice, "text": notice["detail"]})
        return True

    def _notify(self, notice: dict[str, Any]) -> None:
        fields = ("kind", "title", "text", "task_id", "conversation_id", "approval_id", "cut")
        self._tell_all({"type": "notify", **{k: notice[k] for k in fields if k in notice}})

    def _all_done(self) -> None:
        """Once after the last task: nothing runs, no queue waits, and it stays so."""
        if self._finished is None:
            return
        with self.ctx.db.read() as conn:
            running = snapshot.running_tasks(conn, self.turns.runs.active())
            queued = conn.execute("SELECT 1 FROM conversation_queue LIMIT 1").fetchone()
            if running or queued:
                self._quiet_since = None
                return
            self._quiet_since = self._quiet_since or time.monotonic()
            if time.monotonic() - self._quiet_since < QUIET_SECONDS:
                return
            messages = conversations_repo.messages_for_task(conn, self._finished["task_id"])
        said = [m.content for m in messages if m.role == MessageRole.ASSISTANT]
        self._notify({**self._finished, "kind": "all_done", "text": said[-1][:300] if said else ""})
        self._finished = self._quiet_since = None

    def _live(self, device: Device, changed: bool) -> None:
        """New messages and changes, for a phone whose app is on screen."""
        with self._watching:
            watch = self._watches.get(device.id)
            if watch is None:
                return
            now = time.monotonic()
            if now > watch.until:
                self._watches.pop(device.id, None)
                return
            if self._live_left() <= 0:
                return
            if changed and watch.conversation_id:
                for message in snapshot.messages(
                    self.ctx, watch.conversation_id, after=watch.message_id
                ):
                    watch.message_id = message["id"]
                    self._tell(
                        device,
                        {
                            "type": "message",
                            "conversation_id": watch.conversation_id,
                            "message": message,
                        },
                        live=True,
                    )
            self._tell_work(device, watch, changed)
            if now - watch.told_at < UPDATE_SECONDS or now - watch.looked_at < UPDATE_SECONDS:
                return
            watch.looked_at = now
            seen = self._snapshot(device)
            new = {key: value for key, value in seen.items() if watch.known.get(key) != value}
            if not new or (
                _without_activity(new) == _without_activity({k: watch.known.get(k) for k in new})
                # Open details tell the activity themselves.
                and (watch.task_id or now - watch.told_at < ACTIVITY_SECONDS)
            ):
                return
            watch.known, watch.told_at = seen, now
            self._tell(device, {"type": "update", **new}, live=True)


def _need(allowed: bool, what: str) -> None:
    if not allowed:
        raise _Refusal("not_allowed", f"this phone may not {what}; allow it on the PC, under Phone")


def _refused(code: str, text: str) -> dict[str, Any]:
    return {"ok": False, "code": code, "error": text}


def _without_activity(values: dict[str, Any]) -> dict[str, Any]:
    running = values.get("running") or []
    return {**values, "running": [{**task, "activity": ""} for task in running]}
