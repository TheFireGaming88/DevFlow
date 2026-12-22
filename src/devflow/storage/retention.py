"""Retention of raw execution artifacts (CONV-008).

Only what the user configured is removed, and only for finished tasks: the raw
runtime output stored as events (assistant text, tool calls and their results, API
retry notices) and attachment files. DevFlow's own records stay: tasks, state
changes, decisions, approvals, outcomes and validation, messages, workflow steps,
token counts and approved knowledge. Claude Code keeps its own session transcripts
under its own settings; DevFlow does not change them.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from devflow.config.settings import RetentionSettings
from devflow.core.clock import utcnow
from devflow.domain.enums import TaskState
from devflow.domain.lifecycle import TERMINAL_TASK_STATES
from devflow.storage.db import Database
from devflow.storage.repositories import attachments as attachments_repo
from devflow.storage.repositories import events as events_repo

RAW_EVENT_KINDS = ("runtime.text", "runtime.tool_use", "runtime.tool_result", "runtime.api_retry")
PRUNED_EVENT = "retention.pruned"
_KEEP_LONGER = (TaskState.FAILED.value, TaskState.CANCELLED.value)


@dataclass
class PruneReport:
    dry_run: bool
    events: int = 0
    event_tasks: int = 0
    attachments: int = 0
    images: int = 0
    attachment_bytes: int = 0
    policy: dict[str, Any] = field(default_factory=dict)

    @property
    def anything(self) -> bool:
        return bool(self.events or self.attachments or self.images)

    def as_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "events": self.events,
            "event_tasks": self.event_tasks,
            "attachments": self.attachments,
            "images": self.images,
            "attachment_bytes": self.attachment_bytes,
            "policy": self.policy,
        }


def _cutoff(now: datetime, days: int) -> str:
    return (now - timedelta(days=days)).isoformat(timespec="milliseconds")


def prune(
    db: Database,
    policy: RetentionSettings,
    *,
    dry_run: bool = False,
    now: datetime | None = None,
) -> PruneReport:
    now = now or utcnow()
    report = PruneReport(
        dry_run=dry_run,
        policy={
            "runtime_events_days": policy.runtime_events_days,
            "attachments_days": policy.attachments_days,
            "failed_task_recovery_days": policy.failed_task_recovery_days,
        },
    )
    terminal = sorted(s.value for s in TERMINAL_TASK_STATES)
    kinds = ",".join("?" for _ in RAW_EVENT_KINDS)
    marks = ",".join("?" for _ in terminal)
    removed_dirs: list[Path] = []
    removed_files: list[Path] = []
    with db.transaction() as conn:
        if policy.runtime_events_days is not None:
            done = _cutoff(now, policy.runtime_events_days)
            failed = _cutoff(now, max(policy.runtime_events_days, policy.failed_task_recovery_days))
            where = (
                f"FROM events e JOIN tasks t ON t.id = e.task_id WHERE e.kind IN ({kinds})"
                f" AND t.state IN ({marks}) AND e.created_at <"
                " CASE WHEN t.state IN (?, ?) THEN ? ELSE ? END"
            )
            params = (*RAW_EVENT_KINDS, *terminal, *_KEEP_LONGER, failed, done)
            row = conn.execute(
                f"SELECT COUNT(*) AS n, COUNT(DISTINCT e.task_id) AS t {where}", params
            ).fetchone()
            report.events, report.event_tasks = int(row["n"]), int(row["t"])
            if report.events and not dry_run:
                conn.execute(f"DELETE FROM events WHERE id IN (SELECT e.id {where})", params)
        if policy.attachments_days is not None:
            cutoff = _cutoff(now, policy.attachments_days)
            # Sent with a finished task, or uploaded and never sent.
            rows = conn.execute(
                "SELECT a.* FROM attachments a LEFT JOIN tasks t ON t.id = a.task_id"
                " WHERE a.removed_at IS NULL AND a.created_at < ?"
                f" AND (a.message_id IS NULL OR t.state IN ({marks}))",
                (cutoff, *terminal),
            ).fetchall()
            root = attachments_repo.root(db.path)
            for row in rows:
                report.attachments += 1
                report.attachment_bytes += int(row["size_bytes"])
                if dry_run:
                    continue
                conn.execute(
                    "UPDATE attachments SET removed_at = ? WHERE id = ?",
                    (now.isoformat(timespec="milliseconds"), row["id"]),
                )
                removed_dirs.append((root / row["stored_path"]).parent)
            # What the tasks' tools showed goes with what the user attached.
            shown = conn.execute(
                "SELECT i.* FROM task_images i JOIN tasks t ON t.id = i.task_id"
                f" WHERE i.removed_at IS NULL AND i.created_at < ? AND t.state IN ({marks})",
                (cutoff, *terminal),
            ).fetchall()
            for row in shown:
                report.images += 1
                report.attachment_bytes += int(row["size_bytes"])
                if dry_run:
                    continue
                conn.execute(
                    "UPDATE task_images SET removed_at = ? WHERE id = ?",
                    (now.isoformat(timespec="milliseconds"), row["id"]),
                )
                removed_files.append(db.path.parent / "images" / row["stored_path"])
        if report.anything and not dry_run:
            events_repo.append(conn, PRUNED_EVENT, report.as_dict())
    for folder in removed_dirs:  # after the commit: a failed commit keeps the files
        shutil.rmtree(folder, ignore_errors=True)
    for file in removed_files:
        file.unlink(missing_ok=True)
    return report


def describe(report: PruneReport) -> str:
    verb = "would remove" if report.dry_run else "removed"
    if not report.policy.get("runtime_events_days") and not report.policy.get("attachments_days"):
        return "no retention policy set ([retention] runtime_events_days, attachments_days)"
    parts = []
    if report.policy.get("runtime_events_days"):
        parts.append(f"{report.events} raw runtime events of {report.event_tasks} tasks")
    if report.policy.get("attachments_days"):
        parts.append(
            f"{report.attachments} attachment files and {report.images} screen captures "
            f"({report.attachment_bytes} bytes)"
        )
    return f"{verb} " + " and ".join(parts)
