"""Going on by itself after the usage limit of the plan.

A run that ends at the five-hour limit waits here until the limit resets, and then goes on
in the same session. How many five-hour windows a request may use is the conversation's
choice. The wait is recorded in the event log, so it holds across a restart of DevFlow,
and a stop ends it at once.

A limit that resets later than the next five-hour window (the weekly one) is not waited
for: that could be days, and the user should hear about it.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from devflow.core.clock import utcnow
from devflow.domain.models import Task
from devflow.errors import DevFlowError, ValidationError
from devflow.orchestrator.task_service import TaskService
from devflow.runtimes import usage
from devflow.runtimes.base import AbandonedError, CancelToken
from devflow.storage.db import Database, loads
from devflow.storage.repositories import conversations as conversations_repo

WAIT_EVENT = "limit.waiting"
OVER_EVENT = "limit.over"
DEFAULT_WINDOWS = 3
MAX_WINDOWS = 20
LONGEST_SECONDS = 5 * 3600 + 900  # a five-hour window, and clocks that differ
MARGIN_SECONDS = 45.0
UNKNOWN_SECONDS = 3600.0  # the runtime named no time: look again after this
SAME_RESET = 5  # refused this often after the same reset: it is not over
LOOK_SECONDS = 5.0  # by the wall clock, so that a computer that slept wakes up on time

LIMIT_PROMPT = (
    "The usage limit of the plan interrupted you, and it has reset now. Look at what is "
    "already done, then go on with the request from there and finish it. Do not start over."
)
STOPPED = {
    "off": "Going on after the limit is switched off for this conversation.",
    "used": "This request used the {n} five-hour windows you allow it.",
    "long": "This limit resets on {when}, which is too far away to wait for it.",
    "refused": "Claude refuses work although the limit has reset.",
}


class UsageLimitError(DevFlowError):
    """A small call met the usage limit. ``limit``: what the runtime said about it."""

    def __init__(self, text: str, limit: dict[str, Any] | None) -> None:
        super().__init__(text)
        self.limit = limit


def check_windows(windows: int) -> None:
    if not 1 <= windows <= MAX_WINDOWS:
        raise ValidationError(f"choose 1 to {MAX_WINDOWS} five-hour windows, not {windows}")


def waiting(conn: sqlite3.Connection, task_id: str) -> dict[str, Any] | None:
    """What the task waits for, if it waits for a limit now."""
    row = conn.execute(
        "SELECT kind, payload_json FROM events WHERE task_id = ? AND kind IN (?, ?, ?)"
        " ORDER BY id DESC LIMIT 1",
        (task_id, WAIT_EVENT, OVER_EVENT, "task.state_changed"),
    ).fetchone()
    return loads(row["payload_json"]) if row and row["kind"] == WAIT_EVENT else None


class LimitWaits:
    def __init__(self, db: Database, tasks: TaskService, windows: int = DEFAULT_WINDOWS) -> None:
        self.db = db
        self.tasks = tasks
        self.windows = windows  # for work that chose none
        self.margin = MARGIN_SECONDS

    def windows_of(self, task: Task) -> int:
        if task.conversation_id is None:
            return self.windows
        with self.db.read() as conn:
            chosen = conversations_repo.get(conn, task.conversation_id).limit_windows
        return chosen or self.windows

    def waits_now(self, task_id: str) -> dict[str, Any] | None:
        with self.db.read() as conn:
            return waiting(conn, task_id)

    def finish_wait(
        self, task_id: str, cancel: CancelToken, tell: Callable[[str], None] | None = None
    ) -> bool:
        """Finish a wait DevFlow was closed in. False when the work was stopped."""
        now = self.waits_now(task_id)
        return now is None or self._wait(task_id, float(now["until"]), cancel, tell)

    def go_on(
        self,
        task_id: str,
        limit: dict[str, Any] | None,
        cancel: CancelToken,
        tell: Callable[[str], None] | None = None,
    ) -> str | None:
        """Wait until the limit is over. None: go on; otherwise why the work ends here
        (empty when it was stopped)."""
        task = self.tasks.get(task_id)
        allowed = self.windows_of(task)
        now = utcnow().timestamp()
        resets = _resets_at(limit)
        if resets is None:
            resets = self._last_known(now) or now + UNKNOWN_SECONDS
        if resets - now > LONGEST_SECONDS:
            when = datetime.fromtimestamp(resets, UTC).strftime("%Y-%m-%d %H:%M UTC")
            return STOPPED["long"].format(when=when)
        if allowed <= 1:
            return STOPPED["off"]
        before = [
            int(e.payload.get("resets_at") or 0)
            for e in self.tasks.events(task_id)
            if e.kind == WAIT_EVENT
        ]
        used = len(set(before))
        if int(resets) not in before:
            if used + 1 >= allowed:
                return STOPPED["used"].format(n=allowed)
            used += 1
        elif before.count(int(resets)) >= SAME_RESET:
            return STOPPED["refused"]
        until = max(resets, now) + self.margin
        self.tasks.add_event(
            task_id,
            WAIT_EVENT,
            {"resets_at": int(resets), "until": until, "window": used + 1, "windows": allowed},
        )
        return None if self._wait(task_id, until, cancel, tell) else ""

    def _wait(
        self,
        task_id: str,
        until: float,
        cancel: CancelToken,
        tell: Callable[[str], None] | None,
    ) -> bool:
        if tell is not None:
            when = datetime.fromtimestamp(until).astimezone().strftime("%H:%M")
            tell(f"the usage limit is reached; the work goes on by itself at {when}")
        while (left := until - utcnow().timestamp()) > 0:
            step = min(left, LOOK_SECONDS)
            if cancel.wait(step):
                if cancel.closing:  # the wait goes on when DevFlow starts again
                    raise AbandonedError
                return False
            cancel.paused_seconds += step
        self.tasks.add_event(task_id, OVER_EVENT, {})
        return True

    def _last_known(self, now: float) -> float | None:
        with self.db.read() as conn:
            reading = usage.last_reading(conn)
        window = ((reading or {}).get("windows") or {}).get("five_hour") or {}
        if not window.get("resets_at") or window.get("reset_since"):
            return None
        at = datetime.fromisoformat(window["resets_at"]).timestamp()
        return at if at > now else None


def _resets_at(limit: dict[str, Any] | None) -> float | None:
    """When the limit that stopped the run resets, as the runtime reported it."""
    if not limit:
        return None
    if _is_number(limit.get("resets_at")):
        return float(limit["resets_at"])
    windows = [w for w in (limit.get("windows") or {}).values() if isinstance(w, dict)]
    full = [
        float(w["resets_at"])
        for w in windows
        if _is_number(w.get("resets_at"))
        and _is_number(w.get("utilization"))
        and w["utilization"] >= 1
    ]
    return max(full) if full else None


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)
