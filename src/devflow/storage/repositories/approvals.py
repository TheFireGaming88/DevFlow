from __future__ import annotations

import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.enums import ActionCategory, ApprovalState
from devflow.domain.models import Approval
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads


def _row(row: sqlite3.Row) -> Approval:
    data = dict(row)
    hint = loads(data.pop("resolution_hint_json")) or {}
    return Approval(**data, resolution_hint=hint)


def create(
    conn: sqlite3.Connection,
    *,
    category: ActionCategory,
    target: str,
    description: str,
    consequences: str = "",
    task_id: str | None = None,
    session_id: str | None = None,
    resolution_hint: dict[str, Any] | None = None,
) -> Approval:
    approval = Approval(
        id=new_id("apr"),
        task_id=task_id,
        session_id=session_id,
        category=category,
        target=target,
        description=description,
        consequences=consequences,
        resolution_hint=resolution_hint or {},
        requested_at=utcnow_iso(),
    )
    conn.execute(
        "INSERT INTO approvals(id, task_id, session_id, category, target, description,"
        " consequences, resolution_hint_json, state, requested_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            approval.id,
            approval.task_id,
            approval.session_id,
            approval.category.value,
            approval.target,
            approval.description,
            approval.consequences,
            dumps(approval.resolution_hint),
            approval.state.value,
            approval.requested_at,
        ),
    )
    return approval


def get(conn: sqlite3.Connection, approval_id: str) -> Approval:
    row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"approval {approval_id} not found")
    return _row(row)


def list_approvals(
    conn: sqlite3.Connection,
    *,
    state: ApprovalState | None = None,
    task_id: str | None = None,
    limit: int = 100,
) -> list[Approval]:
    sql = "SELECT * FROM approvals WHERE 1=1"
    params: list[object] = []
    if state:
        sql += " AND state = ?"
        params.append(state.value)
    if task_id:
        sql += " AND task_id = ?"
        params.append(task_id)
    sql += " ORDER BY requested_at DESC, id DESC LIMIT ?"
    params.append(limit)
    return [_row(r) for r in conn.execute(sql, params)]


def set_hint(conn: sqlite3.Connection, approval_id: str, hint: dict[str, Any]) -> None:
    conn.execute(
        "UPDATE approvals SET resolution_hint_json = ? WHERE id = ?", (dumps(hint), approval_id)
    )


def decide(
    conn: sqlite3.Connection,
    approval_id: str,
    state: ApprovalState,
    *,
    decided_by: str,
    channel: str,
    note: str | None = None,
) -> Approval:
    conn.execute(
        "UPDATE approvals SET state = ?, decided_at = ?, decided_by = ?, channel = ?,"
        " decision_note = ? WHERE id = ?",
        (state.value, utcnow_iso(), decided_by, channel, note, approval_id),
    )
    return get(conn, approval_id)
