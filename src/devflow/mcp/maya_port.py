"""Run Python inside a running Maya through its command port.

Maya's ``commandPort`` (Autodesk's Python command reference, Maya 2027) runs what a
local program sends and closes the connection when a command is longer than its
buffer (4096 characters by default). So the script goes into a private temporary
file, one short line asks Maya to run it, and the answer comes back in a second file.

The port has no authentication: while it is open, any program of the same computer
can run code in Maya. DevFlow only connects to this computer.
"""

from __future__ import annotations

import json
import socket
import tempfile
import time
from pathlib import Path
from typing import Any

from devflow.errors import DevFlowError

DEFAULT_PORT = 7002
HOST = "127.0.0.1"
CONNECT_TIMEOUT = 3.0
SCRIPT_TIMEOUT = 600.0
REPLY_GRACE = 3.0  # after Maya replied, how long its answer file may still take
MAX_OUTPUT = 20_000


def open_command(port: int = DEFAULT_PORT) -> str:
    """What the user runs once in Maya's Script Editor (Python tab)."""
    return f'import maya.cmds as cmds; cmds.commandPort(name="{HOST}:{port}", sourceType="python")'


def close_command(port: int = DEFAULT_PORT) -> str:
    return f'import maya.cmds as cmds; cmds.commandPort(name="{HOST}:{port}", close=True)'


class MayaError(DevFlowError):
    """Maya could not be reached or did not answer."""


# Runs inside Maya. One undo step per script, so a single Ctrl+Z takes it back.
_JOB = r"""
def _devflow_job(folder):
    import contextlib, io, json, os, traceback
    import maya.cmds as cmds
    with open(os.path.join(folder, "job.json"), encoding="utf-8") as fh:
        job = json.load(fh)
    out = io.StringIO()
    answer = {"ok": True, "result": None}
    if job["undo"]:
        cmds.undoInfo(openChunk=True, chunkName="DevFlow script")
    try:
        with contextlib.redirect_stdout(out):
            if job["language"] == "mel":
                import maya.mel as mel
                value = mel.eval(job["code"])
            else:
                scope = {"__name__": "__devflow__", "cmds": cmds, "args": job["args"]}
                exec(compile(job["code"], "<devflow script>", "exec"), scope)
                value = scope.get("result")
        try:
            json.dumps(value)
        except (TypeError, ValueError):
            value = repr(value)
        answer["result"] = value
    except BaseException:
        answer = {"ok": False, "error": traceback.format_exc()}
    finally:
        if job["undo"]:
            cmds.undoInfo(closeChunk=True)
    answer["stdout"] = out.getvalue()
    part = os.path.join(folder, "answer.part")
    with open(part, "w", encoding="utf-8") as fh:
        json.dump(answer, fh)
    os.replace(part, os.path.join(folder, "answer.json"))

_devflow_job(DEVFLOW_FOLDER)
"""


def run(
    code: str,
    *,
    language: str = "python",
    args: dict[str, Any] | None = None,
    undo: bool = True,
    port: int = DEFAULT_PORT,
    timeout: float = SCRIPT_TIMEOUT,
) -> dict[str, Any]:
    """Run a script in Maya: ``{"ok", "result", "stdout"}`` or ``{"ok": False, "error"}``."""
    with tempfile.TemporaryDirectory(prefix="devflow-maya-") as tmp:
        folder = Path(tmp)
        job = {"code": code, "language": language, "args": args or {}, "undo": undo}
        (folder / "job.json").write_text(json.dumps(job), encoding="utf-8")
        (folder / "job.py").write_text(_JOB, encoding="utf-8")
        where = folder.as_posix()
        line = (
            # ASCII only: a user name with an accent must not depend on Maya's code page.
            f"exec(compile(open({where + '/job.py'!a}, encoding='utf-8').read(), "
            f"'devflow', 'exec'), {{'DEVFLOW_FOLDER': {where!a}}})"
        )
        answer = _exchange(line, folder / "answer.json", port, timeout)
    for key in ("stdout", "error"):
        text = answer.get(key)
        if isinstance(text, str) and len(text) > MAX_OUTPUT:
            answer[key] = text[:MAX_OUTPUT] + f"\n[cut: {len(text)} characters in all]"
    return answer


def _exchange(line: str, answer: Path, port: int, timeout: float) -> dict[str, Any]:
    try:
        conn = socket.create_connection((HOST, port), timeout=CONNECT_TIMEOUT)
    except OSError as exc:
        raise MayaError(
            f"nothing listens on {HOST}:{port}. Open Maya with 'Open the connection when Maya "
            "starts' on in DevFlow, or run this in Maya's Script Editor, on a Python tab: "
            + open_command(port)
        ) from exc
    reply = b""
    deadline = time.monotonic() + timeout
    grace: float | None = None
    with conn:
        conn.settimeout(0.1)
        conn.sendall(line.encode("utf-8"))
        while time.monotonic() < deadline:
            found = _read(answer)
            if found is not None:
                _drain(conn)
                return found
            if grace is not None:
                if time.monotonic() > grace:
                    break
                time.sleep(0.05)
                continue
            try:
                chunk = conn.recv(4096)
            except TimeoutError:
                continue
            except OSError:
                chunk = b""
            reply += chunk
            if not chunk or reply.endswith(b"\0"):
                grace = time.monotonic() + REPLY_GRACE
        else:
            raise MayaError(
                f"Maya did not finish within {timeout:.0f}s. It may be busy, showing a dialog, or "
                "still running the script; look at Maya before trying again."
            )
    said = reply.decode("utf-8", errors="replace").strip("\0\n ")
    raise MayaError(
        f"Maya answered without running the script{': ' + said[:500] if said else ''}. The port "
        'must be opened for Python (sourceType="python"): ' + open_command(port)
    )


def _drain(conn: socket.socket) -> None:
    """Take Maya's reply before closing, so that it does not write to a closed port."""
    conn.settimeout(0.5)
    try:
        while (chunk := conn.recv(4096)) and not chunk.endswith(b"\0"):
            pass
    except OSError:
        pass


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


STATUS = """
result = {
    "maya_version": cmds.about(version=True),
    "scene": cmds.file(query=True, sceneName=True) or None,
    "unsaved_changes": bool(cmds.file(query=True, modified=True)),
    "linear_unit": cmds.currentUnit(query=True, linear=True),
    "up_axis": cmds.upAxis(query=True, axis=True),
    "current_frame": cmds.currentTime(query=True),
    "selection": (cmds.ls(selection=True, long=True) or [])[:100],
}
"""

SCENE = """
pattern, limit = args.get("pattern") or "*", int(args.get("limit") or 200)
names = cmds.ls(pattern, type="transform", long=True, recursive=True) or []
objects = []
for name in names[:limit]:
    shapes = cmds.listRelatives(name, shapes=True, fullPath=True, noIntermediate=True) or []
    entry = {
        "name": name,
        "shapes": sorted({cmds.nodeType(s) for s in shapes}),
        "translate": [round(v, 4) for v in cmds.getAttr(name + ".translate")[0]],
        "rotate": [round(v, 4) for v in cmds.getAttr(name + ".rotate")[0]],
        "scale": [round(v, 4) for v in cmds.getAttr(name + ".scale")[0]],
    }
    if "mesh" in entry["shapes"]:
        counts = cmds.polyEvaluate(name, vertex=True, face=True, triangle=True)
        if isinstance(counts, dict):
            entry["mesh"] = counts
    objects.append(entry)
result = {"found": len(names), "listed": len(objects), "objects": objects}
"""

CAPTURE = """
cmds.playblast(
    completeFilename=args["path"], forceOverwrite=True, format="image", compression="png",
    frame=[cmds.currentTime(query=True)], widthHeight=[args["width"], args["height"]],
    percent=100, viewer=False, showOrnaments=False, offScreen=True,
)
result = args["path"]
"""
