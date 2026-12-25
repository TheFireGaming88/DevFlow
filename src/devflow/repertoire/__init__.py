"""What DevFlow can make and has made before: styles with their recipes, and the library of
reusable pieces that goes from project to project."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

SERVER = "devflow_library"
FOLDER = "repertoire"
TRASH = "trash"


def to_trash(home: Path, folder: Path, name: str) -> Path:
    """Put an own style or item aside. Nothing is deleted: the user can bring it back."""
    trash = home / FOLDER / TRASH
    trash.mkdir(parents=True, exist_ok=True)
    return Path(shutil.move(folder, trash / f"{name}-{uuid.uuid4().hex[:8]}"))
