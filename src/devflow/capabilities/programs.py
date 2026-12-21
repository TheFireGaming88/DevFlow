"""Finding programs on the DevFlow host, the way DevFlow itself would run them."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def find_program(program: str, cwd: Path | None) -> str | None:
    """The path of ``program``: a relative path is resolved against ``cwd``, a bare
    name is looked up on PATH. None when it is not there or not executable."""
    if not program:
        return None
    if os.sep in program or (os.altsep and os.altsep in program):
        path = Path(program)
        if not path.is_absolute() and cwd is not None:
            path = cwd / path
        return str(path) if path.is_file() and os.access(path, os.X_OK) else None
    return shutil.which(program)


def program_found(command: list[str], cwd: Path | None) -> bool:
    """Whether a check's program exists, resolved the way the check will run it."""
    return bool(command) and find_program(command[0], cwd) is not None
