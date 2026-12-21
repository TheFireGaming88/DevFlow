"""Plan usage as Claude Code last reported it, shown before a run (CHAT-004)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from devflow.app_context import initialize
from devflow.runtimes.usage import last_reading, usage_line
from tests.integration.test_cli_runtimes import run
from tests.integration.test_web import client_factory  # noqa: F401

# 2026-12-21 04:10 and 10:00 UTC, as Claude Code sends them (epoch seconds).
FIVE = int(datetime(2026, 12, 21, 4, 10, tzinfo=UTC).timestamp())
WEEK = int(datetime(2026, 12, 21, 10, 0, tzinfo=UTC).timestamp())
PAYLOAD = {
    "status": "allowed_warning",
    "windows": {
        "five_hour": {"resets_at": FIVE, "utilization": 0.45},
        "seven_day": {"resets_at": WEEK, "utilization": 0.77},
    },
}


def test_reading_and_windows_that_have_reset(home: Path) -> None:
    ctx = initialize(home)[0]
    with ctx.db.read() as conn:
        assert last_reading(conn) is None
    assert usage_line(None).startswith("not reported yet")
    ctx.tasks.add_event(None, "runtime.rate_limit", {"status": "allowed", "windows": {}})
    ctx.tasks.add_event(None, "runtime.rate_limit", PAYLOAD)  # the latest one counts

    before = datetime(2026, 12, 21, 1, 0, tzinfo=UTC)
    with ctx.db.read() as conn:
        reading = last_reading(conn, now=before)
    assert reading is not None
    assert reading["windows"]["five_hour"] == {
        "utilization": 0.45,
        "resets_at": "2026-12-21T04:10+00:00",
        "reset_since": False,
    }
    line = usage_line(reading)
    assert line.startswith(
        "5-hour window 45%, resets 2026-12-21 04:10 UTC; "
        "7-day window 77%, resets 2026-12-21 10:00 UTC [allowed_warning] (as of "
    )
    assert line.endswith("UTC, last run)")

    between = datetime(2026, 12, 21, 5, 0, tzinfo=UTC)  # the 5-hour window has reset
    with ctx.db.read() as conn:
        reading = last_reading(conn, now=between)
    assert reading is not None
    assert reading["windows"]["five_hour"]["utilization"] is None
    assert usage_line(reading).startswith("5-hour window reset since; 7-day window 77%")


def test_status_cli_and_api_show_it(
    capsys: pytest.CaptureFixture[str],
    home: Path,
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    assert run(capsys, "init")[0] == 0
    _, out, _ = run(capsys, "status")
    assert "plan usage" in out and "not reported yet" in out
    client, _, ctx = client_factory("structured_success.jsonl")
    assert client.get("/api/status").json()["plan_usage"] is None
    ctx.tasks.add_event(None, "runtime.rate_limit", PAYLOAD)
    usage = client.get("/api/status").json()["plan_usage"]
    assert usage["status"] == "allowed_warning" and "seven_day" in usage["windows"]
    _, out, _ = run(capsys, "status")
    assert "7-day window" in out or "reset since" in out
