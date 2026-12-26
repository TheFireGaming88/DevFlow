"""Plan usage as Claude Code last reported it (spec CHAT-004: relevant limits).

Claude Code's stream carries a ``rate_limit_event`` with the subscription's usage
windows (utilization and reset time). There is no supported way to ask for it
outside a run, so DevFlow shows the latest reading it recorded, with the time it was
reported, and marks a window whose reset time has passed as reset since: its old
utilization no longer applies.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

from devflow.core.clock import utcnow

LABELS = {"five_hour": "5-hour window", "seven_day": "7-day window"}


FULL = 0.995


def is_reached(limit: dict[str, Any] | None) -> bool:
    """Whether a report of the runtime says that a window of the plan is used up. The status
    can still read "allowed" then (seen in Claude Code 2.1.358), so the numbers count too."""
    if not limit:
        return False
    if limit.get("status") == "rejected":
        return True
    shares = [w.get("utilization") for w in (limit.get("windows") or {}).values() if w]
    return any(isinstance(s, int | float) and s >= FULL for s in shares)


def last_reading(conn: sqlite3.Connection, now: datetime | None = None) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT payload_json, created_at FROM events WHERE kind = 'runtime.rate_limit'"
        " ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    try:
        payload = json.loads(row["payload_json"])
    except (TypeError, ValueError):
        return None
    current = (now or utcnow()).timestamp()
    windows: dict[str, dict[str, Any]] = {}
    for name, w in (payload.get("windows") or {}).items():
        if not isinstance(w, dict):
            continue
        resets = w.get("resets_at")
        util = w.get("utilization")
        resets_iso = None
        reset_since = False
        if isinstance(resets, int | float) and not isinstance(resets, bool):
            resets_iso = datetime.fromtimestamp(resets, UTC).isoformat(timespec="minutes")
            reset_since = resets <= current
        windows[str(name)] = {
            "utilization": None if reset_since or not isinstance(util, int | float) else util,
            "resets_at": resets_iso,
            "reset_since": reset_since,
        }
    return {"status": payload.get("status"), "reported_at": row["created_at"], "windows": windows}


def usage_line(reading: dict[str, Any] | None) -> str:
    if not reading:
        return "not reported yet (Claude Code reports it during a run)"
    parts = []
    for name, w in reading["windows"].items():
        label = LABELS.get(name, name)
        if w["reset_since"]:
            parts.append(f"{label} reset since")
        elif w["utilization"] is not None:
            when = f", resets {w['resets_at'][:16].replace('T', ' ')} UTC" if w["resets_at"] else ""
            parts.append(f"{label} {round(w['utilization'] * 100)}%{when}")
    status = reading.get("status")
    note = f" [{status}]" if status and status != "allowed" else ""
    shown = "; ".join(parts) or "no windows reported"
    return f"{shown}{note} (as of {reading['reported_at'][:16].replace('T', ' ')} UTC, last run)"
