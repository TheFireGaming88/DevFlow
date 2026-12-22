"""SQLite connection management and migrations.

Design notes:

* One short-lived connection per unit of work (``with db.transaction() as conn``).
  WAL mode lets readers proceed while a writer commits, which suits a local service
  with a CLI, a web server, and background executions.
* Migrations are plain SQL files named ``NNNN_description.sql`` shipped inside the
  package, applied in order, each inside its own transaction, and recorded in
  ``schema_migrations``.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.redaction import redact
from devflow.errors import StorageError

_MIGRATION_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def dumps(value: Any, *, redacted: bool = True) -> str:
    """Serialize JSON for storage, redacting secrets by default."""
    return json.dumps(redact(value) if redacted else value, ensure_ascii=False, sort_keys=True)


def loads(value: str | None) -> Any:
    return None if value is None else json.loads(value)


def _migrations() -> list[tuple[int, str, str]]:
    found: list[tuple[int, str, str]] = []
    package = resources.files("devflow.storage.migrations")
    for entry in package.iterdir():
        match = _MIGRATION_RE.match(entry.name)
        if match:
            found.append((int(match.group(1)), entry.name, entry.read_text(encoding="utf-8")))
    found.sort()
    versions = [v for v, _, _ in found]
    if len(versions) != len(set(versions)):
        raise StorageError("duplicate migration version numbers")
    return found


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _open(self) -> sqlite3.Connection:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path, timeout=10.0, isolation_level=None)
        except (OSError, sqlite3.Error) as exc:
            raise StorageError(f"cannot open database {self.path}: {exc}") from exc
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Open a connection and run the block in one IMMEDIATE transaction."""
        conn = self._open()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            raise StorageError(f"database error: {exc}") from exc
        finally:
            conn.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Open a connection for reads (autocommit, consistent per statement)."""
        conn = self._open()
        try:
            yield conn
        except sqlite3.Error as exc:
            raise StorageError(f"database error: {exc}") from exc
        finally:
            conn.close()

    def schema_version(self) -> int:
        with self.read() as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
            ).fetchone()
            if not exists:
                return 0
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            return int(row["v"] or 0)

    def latest_version(self) -> int:
        migrations = _migrations()
        return migrations[-1][0] if migrations else 0

    def backup_before_migrating(self, folder: Path) -> Path | None:
        """Copy an older database aside before its schema changes; None when not needed."""
        if not self.path.exists():
            return None
        version = self.schema_version()
        if not version or version >= self.latest_version():
            return None
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"devflow-schema-{version}.db"
        conn = self._open()
        try:
            copy = sqlite3.connect(target)
            try:
                conn.backup(copy)
            finally:
                copy.close()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot back up {self.path} to {target}: {exc}") from exc
        finally:
            conn.close()
        return target

    def migrate(self, target: int | None = None) -> list[int]:
        """Apply pending migrations (up to ``target``). Returns the versions applied."""
        conn = self._open()
        applied: list[int] = []
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
            for version, name, sql in _migrations():
                if target is not None and version > target:
                    break
                if version in done:
                    continue
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    for statement in _split_sql(sql):
                        conn.execute(statement)
                    conn.execute(
                        "INSERT INTO schema_migrations(version, name, applied_at) VALUES (?,?,?)",
                        (version, name, utcnow_iso()),
                    )
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    conn.execute("ROLLBACK")
                    raise StorageError(f"migration {name} failed: {exc}") from exc
                applied.append(version)
        except sqlite3.Error as exc:
            raise StorageError(f"cannot migrate {self.path}: {exc}") from exc
        finally:
            conn.close()
        return applied

    def check_ready(self) -> None:
        if not self.path.exists():
            raise StorageError(f"no DevFlow database at {self.path}; run 'devflow init'")
        current = self.schema_version()
        latest = self.latest_version()
        if current < latest:
            raise StorageError(
                f"database schema is at version {current}, expected {latest}; run 'devflow init'"
            )
        if current > latest:
            raise StorageError(
                f"database schema version {current} is newer than this DevFlow ({latest})"
            )


def _split_sql(sql: str) -> list[str]:
    """Split a migration into complete statements using sqlite3.complete_statement.

    This handles semicolons inside triggers (BEGIN ... END;) correctly.
    """
    statements: list[str] = []
    buffer = ""
    for line in sql.splitlines(keepends=True):
        if not buffer and line.strip().startswith("--"):
            continue
        buffer += line
        if sqlite3.complete_statement(buffer):
            stmt = buffer.strip()
            if stmt:
                statements.append(stmt)
            buffer = ""
    if buffer.strip():
        raise StorageError("migration ends with an incomplete SQL statement")
    return statements
