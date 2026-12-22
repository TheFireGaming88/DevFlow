"""Pictures a task's tools returned, kept so the conversation can show them."""

from __future__ import annotations

import base64
import binascii
import hashlib
import sqlite3
from pathlib import Path

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.core.logging_setup import get_logger
from devflow.domain.models import TaskImage
from devflow.errors import NotFoundError
from devflow.runtimes.base import RuntimeImage
from devflow.storage.db import Database

FOLDER = "images"
# Raster formats only, checked by their first bytes: the page shows them in its own origin.
_FORMATS: dict[str, tuple[str, bytes]] = {
    "image/png": ("png", b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": ("jpg", b"\xff\xd8\xff"),
    "image/gif": ("gif", b"GIF8"),
    "image/webp": ("webp", b"RIFF"),
}
MAX_BYTES = 20 * 1024 * 1024

log = get_logger("images")


def root(db_path: Path) -> Path:
    return db_path.parent / FOLDER


def _image(row: sqlite3.Row) -> TaskImage:
    return TaskImage(**dict(row))


class ImageService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def save(self, task_id: str, image: RuntimeImage) -> TaskImage | None:
        """Keep a picture; None when it is not one the page can show."""
        extension, start = _FORMATS.get(image.media_type, ("", b""))
        try:
            data = base64.b64decode(image.data, validate=True)
        except (binascii.Error, ValueError):
            data = b""
        if not extension or not data.startswith(start) or len(data) > MAX_BYTES:
            log.info("a tool of %s returned a picture DevFlow does not show", task_id)
            return None
        digest = hashlib.sha256(data).hexdigest()
        with self.db.transaction() as conn:
            known = conn.execute(
                "SELECT * FROM task_images WHERE task_id = ? AND sha256 = ?", (task_id, digest)
            ).fetchone()
            if known is not None:
                return _image(known)
            image_id = new_id("img")
            saved = TaskImage(
                id=image_id,
                task_id=task_id,
                media_type=image.media_type,
                size_bytes=len(data),
                sha256=digest,
                stored_path=f"{task_id}/{image_id}.{extension}",
                created_at=utcnow_iso(),
            )
            path = self.path_of(saved)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            conn.execute(
                "INSERT INTO task_images(id, task_id, media_type, size_bytes, sha256,"
                " stored_path, created_at) VALUES (?,?,?,?,?,?,?)",
                (
                    saved.id,
                    saved.task_id,
                    saved.media_type,
                    saved.size_bytes,
                    saved.sha256,
                    saved.stored_path,
                    saved.created_at,
                ),
            )
        return saved

    def get(self, image_id: str) -> TaskImage:
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM task_images WHERE id = ?", (image_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"image {image_id} not found")
        return _image(row)

    def for_task(self, task_id: str) -> list[TaskImage]:
        """The task's pictures that are still there, oldest first."""
        with self.db.read() as conn:
            rows = conn.execute(
                "SELECT * FROM task_images WHERE task_id = ? AND removed_at IS NULL"
                " ORDER BY created_at, id",
                (task_id,),
            ).fetchall()
        return [_image(r) for r in rows]

    def path_of(self, image: TaskImage) -> Path:
        return root(self.db.path) / image.stored_path
