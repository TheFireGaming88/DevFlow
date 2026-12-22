"""Open DevFlow's command port each time Maya starts, if the user turns that on.

Maya runs ``<MAYA_APP_DIR>/<version>/scripts/userSetup.py`` at startup (Autodesk,
"Initializing the Maya Python environment"; "File path variables" gives the default
folders). DevFlow adds one marked block to that file and takes only that block out
again. Everything else in the file belongs to the user and stays.

The command port has no sign-in, so the switch is off until the user turns it on.
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from devflow.errors import NotFoundError, ValidationError
from devflow.mcp.maya_port import DEFAULT_PORT, HOST

START = "# >>> DevFlow: lets DevFlow work in this Maya (switch it off in DevFlow, Connections)"
END = "# <<< DevFlow"
_START, _END = re.compile(r"^# >>> DevFlow:", re.M), re.compile(r"^# <<< DevFlow", re.M)
# Never from one start line across another: what lies between may be the user's.
_BLOCK = re.compile(
    r"(?:\r?\n)?^# >>> DevFlow:(?:(?!^# >>> DevFlow:).)*?^# <<< DevFlow[^\n]*\n?", re.S | re.M
)
_VERSION = re.compile(r"20\d\d")


def _block(port: int) -> str:
    # Deferred, because Maya's commands are not ready while userSetup.py runs. A failure
    # here must never get in the way of Maya's own start.
    return f'''{START}
try:
    import maya.utils

    def _devflow_open_port():
        import maya.cmds as cmds

        if cmds.about(batch=True):
            return
        try:
            cmds.commandPort(name="{HOST}:{port}", sourceType="python")
        except RuntimeError as exc:  # open already, or taken by another Maya
            print("DevFlow: port {port} not opened: %s" % exc)

    maya.utils.executeDeferred(_devflow_open_port)
except Exception as exc:
    print("DevFlow: %s" % exc)
{END}
'''


@dataclass(frozen=True)
class MayaVersion:
    version: str
    file: Path
    enabled: bool

    def as_dict(self) -> dict[str, object]:
        return {"version": self.version, "file": str(self.file), "enabled": self.enabled}


def documents_folder() -> Path:
    """The user's Documents, which OneDrive or a policy may have moved (Windows)."""
    if sys.platform == "win32":
        import winreg

        shell = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, shell) as key:
                value, _ = winreg.QueryValueEx(key, "Personal")
            return Path(os.path.expandvars(str(value)))
        except OSError:
            pass
    return Path.home() / "Documents"


def maya_folder(env: Mapping[str, str] | None = None, platform: str = sys.platform) -> Path:
    given = (env if env is not None else os.environ).get("MAYA_APP_DIR")
    if given:
        return Path(given)
    if platform == "win32":
        return documents_folder() / "maya"
    if platform == "darwin":
        return Path.home() / "Library" / "Preferences" / "Autodesk" / "maya"
    return Path.home() / "maya"


def versions(folder: Path | None = None) -> list[MayaVersion]:
    """The Maya versions that were started on this computer at least once, newest first."""
    root = folder or maya_folder()
    try:
        names = sorted((p.name for p in root.iterdir() if p.is_dir()), reverse=True)
    except OSError:
        return []
    out = []
    for name in names:
        if _VERSION.fullmatch(name):
            file = root / name / "scripts" / "userSetup.py"
            try:
                enabled = _BLOCK.search(_read(file)) is not None
            except (OSError, ValidationError):  # one odd file must not hide the others
                enabled = False
            out.append(MayaVersion(name, file, enabled))
    return out


def set_startup(
    version: str, enabled: bool, *, folder: Path | None = None, port: int = DEFAULT_PORT
) -> list[MayaVersion]:
    found = next((v for v in versions(folder) if v.version == version), None)
    if found is None:
        raise NotFoundError(f"Maya {version} was never started here; open it once, then try again")
    before = _read(found.file)
    text = _BLOCK.sub("", before)
    if _START.search(text) or _END.search(text):
        raise ValidationError(
            f"DevFlow's part of {found.file} was edited, so DevFlow cannot tell it from your own "
            "lines. Open the file, delete the lines from '# >>> DevFlow' to '# <<< DevFlow', "
            "then try again"
        )
    if enabled:
        separator = "" if not text or text.endswith("\n") else "\n"
        text = f"{text}{separator}\n{_block(port)}" if text else _block(port)
    part = found.file.with_name("userSetup.py.devflow-part")
    try:
        saved = found.file.with_name("userSetup.py.before-devflow")
        if before.strip() and not _BLOCK.search(before) and not saved.exists():
            saved.write_bytes(before.encode("utf-8"))
        if text.strip():
            found.file.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(text.encode("utf-8"))
            os.replace(part, found.file)
        elif found.file.exists():
            found.file.unlink()  # it held nothing but DevFlow's block
    except OSError as exc:
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)
        raise ValidationError(f"{found.file} could not be changed: {exc}") from exc
    return versions(folder)


def _read(file: Path) -> str:
    try:
        # Bytes, so that the user's own line endings survive.
        return file.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError as exc:
        raise ValidationError(
            f"{file} is not UTF-8, so DevFlow leaves it alone; open the port by hand"
        ) from exc
