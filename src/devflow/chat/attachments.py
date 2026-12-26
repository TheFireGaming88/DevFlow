"""Files the user attaches to a chat message (CHAT-010).

An attachment is copied into the DevFlow home, outside the project folder, so a
task's changes (git snapshots of the project) never include it. Only the runtime of
the task it was sent with gets access: its folder is passed to Claude Code with
``--add-dir``, and the prompt names the file so the model reads it with its Read
tool (images and PDFs included). Nothing is read or interpreted by DevFlow itself.
"""

from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import shutil
import tempfile
from pathlib import Path

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.models import Attachment
from devflow.errors import ValidationError
from devflow.media.files import WATCHED
from devflow.storage.db import Database
from devflow.storage.repositories import attachments as attachments_repo
from devflow.storage.repositories import conversations as conversations_repo

MAX_BYTES = 20 * 1024 * 1024  # per file
MAX_MEDIA_BYTES = 500 * 1024 * 1024  # a video or a sound: it is watched, not read
MAX_PER_MESSAGE = 10
_UNSAFE = re.compile(r"[^\w.\- ]+")


def safe_filename(name: str) -> str:
    """The base name with path parts, control and shell characters removed."""
    base = re.split(r"[/\\]", name.strip())[-1]
    base = _UNSAFE.sub("_", base).strip(" .")
    if len(base) > 120:
        stem, dot, ext = base.rpartition(".")
        base = (stem[: 110 - len(ext)] + dot + ext) if dot and len(ext) <= 10 else base[:120]
    return base or "attachment"


def media_type_of(filename: str, declared: str | None = None) -> str:
    guessed, _ = mimetypes.guess_type(filename)
    if guessed:
        return guessed
    if declared and re.fullmatch(r"[\w.+-]+/[\w.+-]+", declared):
        return declared.lower()
    return "application/octet-stream"


def human_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def is_media(filename: str) -> bool:
    """A video or a sound, which the media tools watch and listen to."""
    return Path(filename).suffix.lower() in WATCHED and not filename.lower().endswith(".gif")


def limit_for(filename: str) -> int:
    return MAX_MEDIA_BYTES if is_media(filename) else MAX_BYTES


def check_size(filename: str, size: int) -> None:
    if not size:
        raise ValidationError("the attachment is empty")
    limit = limit_for(filename)
    if size > limit:
        raise ValidationError(
            f"the attachment is {human_size(size)}; the limit is {human_size(limit)}"
        )


class AttachmentService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.root = attachments_repo.root(db.path)

    def add_bytes(
        self, conversation_id: str, filename: str, data: bytes, *, media_type: str | None = None
    ) -> Attachment:
        check_size(filename, len(data))
        self.root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.root, prefix=".new-", delete=False) as new:
            new.write(data)
        return self.take(conversation_id, filename, Path(new.name), media_type=media_type)

    def take(
        self, conversation_id: str, filename: str, new: Path, *, media_type: str | None = None
    ) -> Attachment:
        """Move a file that was written into the attachments' folder to its place."""
        try:
            return self._take(conversation_id, filename, new, media_type)
        finally:
            new.unlink(missing_ok=True)

    def _take(
        self, conversation_id: str, filename: str, new: Path, media_type: str | None
    ) -> Attachment:
        size = new.stat().st_size
        check_size(filename, size)
        with self.db.read() as conn:
            conversations_repo.get(conn, conversation_id)
        name = safe_filename(filename)
        attachment_id = new_id("att")
        relative = Path(conversation_id) / attachment_id / name
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with new.open("rb") as fh:
            digest = hashlib.file_digest(fh, "sha256").hexdigest()
        os.replace(new, target)
        record = Attachment(
            id=attachment_id,
            conversation_id=conversation_id,
            filename=name,
            media_type=media_type_of(name, media_type),
            size_bytes=size,
            sha256=digest,
            stored_path=relative.as_posix(),
            created_at=utcnow_iso(),
        )
        try:
            with self.db.transaction() as conn:
                attachments_repo.create(conn, record)
        except Exception:
            shutil.rmtree(target.parent, ignore_errors=True)
            raise
        return record

    def add_file(self, conversation_id: str, path: Path) -> Attachment:
        if not path.is_file():
            raise ValidationError(f"not a file: {path}")
        check_size(path.name, path.stat().st_size)
        self.root.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.root, prefix=".new-")
        os.close(fd)
        shutil.copyfile(path, name)
        return self.take(conversation_id, path.name, Path(name))

    def get(self, attachment_id: str) -> Attachment:
        with self.db.read() as conn:
            return attachments_repo.get(conn, attachment_id)

    def path_of(self, attachment: Attachment) -> Path:
        return self.root / attachment.stored_path

    def discard(self, attachment_id: str) -> None:
        """Remove an uploaded file that was not sent with a message."""
        with self.db.transaction() as conn:
            current = attachments_repo.get(conn, attachment_id)
            if current.message_id is not None:
                raise ValidationError(
                    f"attachment {attachment_id} was sent with a message and stays with it"
                )
            conn.execute("DELETE FROM attachments WHERE id = ?", (attachment_id,))
        shutil.rmtree(self.path_of(current).parent, ignore_errors=True)

    def for_conversation(self, conversation_id: str) -> list[Attachment]:
        with self.db.read() as conn:
            return attachments_repo.for_conversation(conn, conversation_id)


def check_count(attachment_ids: list[str]) -> None:
    if len(set(attachment_ids)) > MAX_PER_MESSAGE:
        raise ValidationError(f"at most {MAX_PER_MESSAGE} attachments per message")


REFERENCES = (
    "A picture that shows how something shall look is the measure for it, above your own taste and "
    "above any style's recipe. Before you build, note what it dictates (shapes and proportions, "
    "corners and outlines, colours as hex values, surface, light, how much detail) and afterwards "
    "hold your result beside it, point by point. When you cannot come close, say so in the answer."
)


def prompt_section(attachments: list[Attachment], root: Path) -> str | None:
    """The prompt lines that tell the runtime where the attached files are."""
    if not attachments:
        return None
    lines = [
        "# Attached files",
        "",
        "The user attached these files to the request. Read each one with your Read tool "
        "before relying on it (images and PDFs included); they are outside the project "
        "folder, so do not edit or move them. Watch and listen to a video or a sound with "
        "media_watch:",
    ]
    for a in attachments:
        if a.removed_at:
            lines.append(f"- {a.filename}: removed by the retention policy on {a.removed_at[:10]}")
            continue
        path = (root / a.stored_path).resolve()
        lines.append(f"- {a.filename} ({a.media_type}, {human_size(a.size_bytes)}): {path}")
    if any(a.media_type.startswith("image/") and not a.removed_at for a in attachments):
        lines += ["", REFERENCES]
    return "\n".join(lines)


def folders(attachments: list[Attachment], root: Path) -> list[Path]:
    """The folders to pass to the runtime, one per attachment and nothing more."""
    return list(
        dict.fromkeys(
            (root / a.stored_path).resolve().parent for a in attachments if not a.removed_at
        )
    )
