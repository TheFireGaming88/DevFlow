"""Run Python inside a running Maya through its command port.

Maya's ``commandPort`` (Autodesk's Python command reference, Maya 2027) runs what a
local program sends and closes the connection when a command is longer than its
buffer (4096 characters by default). So the script goes into a private temporary
file, one short line asks Maya to run it, and the answer comes back in a second file.

The port has no authentication: while it is open, any program of the same computer
can run code in Maya. DevFlow only connects to this computer.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import socket
import sys
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from devflow.core.processes import programs
from devflow.errors import DevFlowError

DEFAULT_PORT = 7002
PORTS = range(DEFAULT_PORT, DEFAULT_PORT + 10)  # Maya takes the first that is free
MCP_PORTS = range(27210, 27220)  # of Maya's own MCP server: it answers, and runs no script
ANNOUNCED = "devflow-ports"  # in Maya's folder: one file per open Maya, named by its process
HOST = "127.0.0.1"
CONNECT_TIMEOUT = 3.0
CONNECT_PATIENCE = 15.0  # while Maya runs
SCRIPT_TIMEOUT = 600.0
REPLY_GRACE = 3.0  # after Maya replied, how long its answer file may still take
MAX_OUTPUT = 20_000
SHAPES = Path(__file__).with_name("maya_shapes.py")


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


def announced() -> list[int]:
    """The ports that the Mayas open now wrote down, the Maya started last first: an older one
    may be a leftover that hangs."""
    try:
        files = list((maya_folder() / ANNOUNCED).iterdir())
    except OSError:
        return []
    running = programs()
    mayas = {str(p.pid) for p in running if is_maya(p.name)}
    out: list[tuple[float, int]] = []
    for file in files:
        with contextlib.suppress(OSError, ValueError):
            if file.name in mayas or not running:
                out.append((file.stat().st_mtime, int(file.read_text(encoding="ascii"))))
            elif time.time() - file.stat().st_mtime > 86400:  # its Maya is long gone
                file.unlink()
    return [port for _, port in sorted(out, reverse=True)]


def candidates(given: int = DEFAULT_PORT) -> list[int]:
    """Where to look for Maya. What Maya wrote down counts more than what somebody typed."""
    typed = DEFAULT_PORT if given in MCP_PORTS else given
    return list(dict.fromkeys([*announced(), typed]))


def reach(given: int = DEFAULT_PORT) -> socket.socket:
    """The first of them that accepts; OSError when none does."""
    problem: OSError = ConnectionRefusedError()
    for port in candidates(given):
        try:
            return socket.create_connection((HOST, port), timeout=CONNECT_TIMEOUT)
        except OSError as exc:
            problem = exc
    raise problem


def answers(given: int = DEFAULT_PORT) -> bool:
    """Whether Maya really runs a script there: an open port alone may be another program's."""
    try:
        reach(given).close()
        run("result = 1", undo=False, port=given, timeout=5)
    except OSError:
        return False
    except MayaError as exc:
        # Silence is a busy Maya only where Maya itself said that it listens.
        return exc.state == "busy" and bool(announced())
    return True


class MayaError(DevFlowError):
    """Maya could not be reached or did not answer. ``state``: silent when nothing listens,
    busy when it took the job and did not answer, else wrong."""

    def __init__(self, message: str, state: str = "wrong") -> None:
        super().__init__(message)
        self.state = state


# Runs inside Maya. One undo step per script, so a single Ctrl+Z takes it back.
_JOB = r"""
def _devflow_job(folder):
    import contextlib, io, json, linecache, math, os, sys, traceback
    import maya.cmds as cmds
    with open(os.path.join(folder, "job.json"), encoding="utf-8") as fh:
        job = json.load(fh)
    out = io.StringIO()
    answer = {"ok": True, "result": None}
    if job["undo"]:
        cmds.undoInfo(openChunk=True, chunkName="DevFlow script")
    # So that an error shows the line of the script and not only its number.
    for name, code in (("<devflow script>", job["code"]), ("<devflow shapes>", job["shapes"])):
        linecache.cache[name] = (len(code), None, code.splitlines(True), name)
    try:
        with contextlib.redirect_stdout(out):
            if job["language"] == "mel":
                import maya.mel as mel
                value = mel.eval(job["code"])
            else:
                scope = {"__name__": "__devflow__", "cmds": cmds, "args": job["args"],
                         "math": math, "FOLDER": job["project"]}
                if job["shapes"]:
                    import types
                    scope["shapes"] = types.ModuleType("shapes")
                    exec(compile(job["shapes"], "<devflow shapes>", "exec"),
                         scope["shapes"].__dict__)
                exec(compile(job["code"], "<devflow script>", "exec"), scope)
                value = scope.get("result")
        try:
            json.dumps(value)
        except (TypeError, ValueError):
            value = repr(value)
        answer["result"] = value
    except BaseException:
        kind, problem, trace = sys.exc_info()
        # The first step is this function: what matters starts in the script.
        lines = (traceback.format_exception(kind, problem, trace.tb_next) if trace.tb_next
                 else traceback.format_exception_only(kind, problem))
        answer = {"ok": False, "error": "".join(lines)}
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
    project: str = "",
) -> dict[str, Any]:
    """Run a script in Maya: ``{"ok", "result", "stdout"}`` or ``{"ok": False, "error"}``.
    ``project``: the folder a script finds as ``FOLDER``."""
    with tempfile.TemporaryDirectory(prefix="devflow-maya-") as tmp:
        folder = Path(tmp)
        # DevFlow's own functions for well-built geometry go along when a script uses them.
        shapes = SHAPES.read_text(encoding="utf-8") if re.search(r"\bshapes\b", code) else ""
        job = {
            "code": code, "language": language, "args": args or {}, "undo": undo, "shapes": shapes,
            "project": project,
        }  # fmt: skip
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


def is_maya(name: str) -> bool:
    return name.removesuffix(".exe") in ("maya", "maya.bin")


def _connect(port: int) -> socket.socket:
    """While Maya runs, its port may be on its way: Maya opens it at the end of its start, and
    DevFlow's lines in its start file open it again when it was closed."""
    until = time.monotonic() + CONNECT_PATIENCE
    while True:
        try:
            return reach(port)
        except OSError:
            if time.monotonic() >= until or not any(is_maya(p.name) for p in programs()):
                raise
            time.sleep(1)


def _exchange(line: str, answer: Path, port: int, timeout: float) -> dict[str, Any]:
    try:
        conn = _connect(port)
    except OSError as exc:
        raise MayaError(
            "Maya's connection to DevFlow is not open. Open Maya; if it is open, restart it once: "
            "it opens the connection by itself when 'Open the connection when Maya starts' is on "
            "in DevFlow.",
            "silent",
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
                "still running the script; look at Maya before trying again.",
                "busy",
            )
    said = reply.decode("utf-8", errors="replace").strip("\0\n ")
    raise MayaError(
        "Maya answered without running the script. Restart Maya once: it then opens a connection "
        f"of its own for DevFlow.{' It said: ' + said[:500] if said else ''}"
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
    "playback": [cmds.playbackOptions(query=True, minTime=True),
                 cmds.playbackOptions(query=True, maxTime=True)],
    "time_unit": cmds.currentUnit(query=True, time=True),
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

# One temporary camera looks at the objects from each side, at one frame or at several, which
# then share one sheet. The user's view, selection, time, undo queue and "unsaved changes" mark
# are put back whatever happens.
#
# Attributes of hardwareRenderingGlobals and flags of modelEditor: Maya 2027 Technical
# Documentation. It does not list displayLights="flat", which is what the menu Lighting > Use
# Flat Lighting is about, so a Maya that refuses it gets the default light and says so.
VIEWS = """
import math, os
panel = cmds.getPanel(withFocus=True)
if not panel or cmds.getPanel(typeOf=panel) != "modelPanel":
    shown = [p for p in (cmds.getPanel(visiblePanels=True) or [])
             if cmds.getPanel(typeOf=p) == "modelPanel"]
    if not shown:
        raise RuntimeError("no 3D view is visible in Maya")
    panel = shown[0]
wanted = args.get("objects") or []
missing = [o for o in wanted if not cmds.objExists(o)]
if missing:
    raise RuntimeError("not in the scene: " + ", ".join(missing))
targets = wanted or sorted({p for s in (cmds.ls(type="mesh", long=True, noIntermediate=True,
                            visible=True) or [])
                            for p in (cmds.listRelatives(s, parent=True, fullPath=True) or [])})
if not targets:
    raise RuntimeError("there is nothing to look at: no visible mesh")
z_up = cmds.upAxis(query=True, axis=True) == "z"
angles = {"front": (0, 0), "back": (180, 0), "right": (90, 0), "left": (-90, 0),
          "top": (0, -90), "bottom": (0, 90), "three_quarter": (35, -20),
          "three_quarter_back": (215, -20), "low": (35, 12)}
style, wide, high = args.get("style") or "shaded", args["width"], args["height"]
look = {"displayAppearance": "smoothShaded", "displayLights": "default",
        "displayTextures": style in ("shaded", "flat", "lit"),
        "useDefaultMaterial": style in ("clay", "wire", "xray"),
        "wireframeOnShaded": style == "wire", "xray": style == "xray", "shadows": style == "lit",
        "joints": style == "xray", "nurbsCurves": style == "xray", "locators": False,
        "lights": False, "cameras": False, "ikHandles": False,
        "grid": False, "headsUpDisplay": False, "manipulators": False}
if style == "lit":
    look["displayLights"] = "all"
fine = {"multiSampleEnable": True, "lineAAEnable": True,
        "ssaoEnable": style in ("shaded", "clay", "lit")}
flags = ("camera", *look, "viewSelected")
before = {f: cmds.modelEditor(panel, query=True, **{f: True}) for f in flags}
drawn = {a: cmds.getAttr("hardwareRenderingGlobals." + a) for a in fine}
selection = cmds.ls(selection=True, long=True) or []
unsaved = cmds.file(query=True, modified=True)
undo = cmds.undoInfo(query=True, state=True)
now = cmds.currentTime(query=True)
count = int(args.get("frames") or 0)
if count:
    first, last = args.get("start"), args.get("end")
    first = cmds.playbackOptions(query=True, minTime=True) if first is None else first
    last = cmds.playbackOptions(query=True, maxTime=True) if last is None else last
    step = (last - first) / max(count - 1.0, 1.0)
    whole = 0 if abs(step) >= 1 else 2  # between two frames only when that is asked for
    times = [round(first + step * i, whole) for i in range(count)]
else:
    times = [now]

def shot(path, time):
    cmds.playblast(
        completeFilename=path, forceOverwrite=True, format="image", compression="png",
        frame=[time], widthHeight=[wide, high],
        percent=100, viewer=False, showOrnaments=False, offScreen=True,
        editorPanelName=panel,
    )

def sheet(parts, path):
    try:
        from PySide6 import QtGui
    except ImportError:  # Maya 2024 and older
        from PySide2 import QtGui
    across = min(len(parts), 4)
    page = QtGui.QImage(wide * across, high * ((len(parts) + across - 1) // across),
                        QtGui.QImage.Format.Format_RGB32)
    page.fill(QtGui.QColor("#3a3a3a"))
    painter = QtGui.QPainter(page)
    painter.setPen(QtGui.QColor("white"))
    for i, (part, time) in enumerate(parts):
        x, y = i % across * wide, i // across * high
        painter.drawImage(x, y, QtGui.QImage(part))
        painter.drawText(x + 8, y + 18, "frame %g" % time)
    painter.end()
    page.save(path, "PNG")

if undo:
    cmds.undoInfo(stateWithoutFlush=False)
holder = None
result = {"times": times, "notes": []}
try:
    boxes = []
    for time in times:
        if count:
            cmds.currentTime(time, edit=True)
        boxes.append(cmds.exactWorldBoundingBox(targets))
    box = [min(b[i] for b in boxes) for i in range(3)] + [max(b[i] for b in boxes)
                                                          for i in range(3, 6)]
    centre = [(box[i] + box[i + 3]) / 2.0 for i in range(3)]
    half = [max((box[i + 3] - box[i]) / 2.0, 1e-4) for i in range(3)]
    diagonal = 2 * math.sqrt(sum(h * h for h in half))
    if z_up:  # in the camera's own frame up is y: (x, y, z) there is (x, -z, y) here
        half = [half[0], half[2], half[1]]
    holder = cmds.group(empty=True, name="devflow_view")
    camera, lens = cmds.camera(focalLength=50, filmFit="horizontal")
    camera = cmds.parent(camera, holder)[0]
    lens = cmds.listRelatives(camera, shapes=True, fullPath=True)[0]
    cmds.setAttr(holder + ".rotateX", 90 if z_up else 0)
    cmds.setAttr(holder + ".translate", *centre, type="double3")
    across = math.tan(math.radians(cmds.camera(lens, query=True, horizontalFieldOfView=True)) / 2)
    down = across * high / float(wide)
    if args.get("only"):
        cmds.select(targets, replace=True)
        cmds.modelEditor(panel, edit=True, viewSelected=True)
        cmds.modelEditor(panel, edit=True, addSelected=True)
    cmds.select(clear=True)
    cmds.modelEditor(panel, edit=True, camera=camera, **look)
    if style == "flat":
        try:
            cmds.modelEditor(panel, edit=True, displayLights="flat")
        except RuntimeError:
            result["notes"].append("this Maya refused flat light; the default light was used")
    for attribute, value in fine.items():
        cmds.setAttr("hardwareRenderingGlobals." + attribute, value)
    for view in args["views"]:
        yaw, pitch = (math.radians(a) for a in angles[view])
        right = (math.cos(yaw), 0.0, -math.sin(yaw))
        back = (math.sin(yaw) * math.cos(pitch), -math.sin(pitch), math.cos(yaw) * math.cos(pitch))
        upward = (math.sin(yaw) * math.sin(pitch), math.cos(pitch), math.cos(yaw) * math.sin(pitch))
        away = 0.0
        for corner in range(8):  # as near as every corner of the box allows
            p = [half[i] if corner >> i & 1 else -half[i] for i in range(3)]
            u, v, w = (sum(a * b for a, b in zip(axis, p)) for axis in (right, upward, back))
            away = max(away, w + max(abs(u) / across, abs(v) / down) * 1.08)
        cmds.setAttr(camera + ".translate", *[b * away for b in back], type="double3")
        cmds.setAttr(camera + ".rotate", math.degrees(pitch), math.degrees(yaw), 0, type="double3")
        cmds.setAttr(lens + ".nearClipPlane", max(away - diagonal, away / 1000.0))
        cmds.setAttr(lens + ".farClipPlane", away + diagonal * 20)
        path = os.path.join(args["folder"], view + ".png").replace(os.sep, "/")
        if count:
            parts = [(path + ".%d.png" % i, time) for i, time in enumerate(times)]
            for part, time in parts:
                shot(part, time)
            sheet(parts, path)
        else:
            shot(path, now)
finally:
    if count:
        cmds.currentTime(now, edit=True)
    for attribute, value in drawn.items():
        cmds.setAttr("hardwareRenderingGlobals." + attribute, value)
    if not before["viewSelected"]:
        cmds.modelEditor(panel, edit=True, viewSelected=False)
    for flag in flags[:-1]:
        cmds.modelEditor(panel, edit=True, **{flag: before[flag]})
    if holder and cmds.objExists(holder):
        cmds.delete(holder)
    if selection:
        cmds.select(selection, replace=True)
    else:
        cmds.select(clear=True)
    if undo:
        cmds.undoInfo(stateWithoutFlush=True)
    if not unsaved:
        cmds.file(modified=False)
"""

# Only the numbers: devflow.mcp.mesh_check judges them.
MESHES = """
import maya.api.OpenMaya as om
wanted = args.get("objects") or []
missing = [o for o in wanted if not cmds.objExists(o)]
if missing:
    raise RuntimeError("not in the scene: " + ", ".join(missing))
if wanted:
    shapes = cmds.ls(wanted, dagObjects=True, type="mesh", long=True, noIntermediate=True) or []
else:
    shapes = cmds.ls(type="mesh", long=True, noIntermediate=True) or []
meshes, notes, left = [], [], 400000
for shape in shapes[:300]:
    selected = om.MSelectionList()
    selected.add(shape)
    mesh = om.MFnMesh(selected.getDagPath(0))
    node = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
    if mesh.numPolygons > left:
        notes.append("%s has %d faces: too many to look at here" % (node, mesh.numPolygons))
        continue
    left -= mesh.numPolygons
    counts, connects = mesh.getVertices()
    uv_counts = uv_ids = us = vs = ()
    if mesh.numUVs():
        uv_counts, uv_ids = mesh.getAssignedUVs()
        us, vs = mesh.getUVs()
    history = [n for n in (cmds.listHistory(shape, pruneDagObjects=True) or [])
               if cmds.nodeType(n) not in ("groupId", "groupParts", "objectSet", "shadingEngine",
                                           "tweak", "geomBind", "skinCluster", "blendShape",
                                           "dagPose", "displayLayer")]
    meshes.append({
        "name": node,
        "points": [[p.x, p.y, p.z] for p in mesh.getPoints(om.MSpace.kWorld)],
        "counts": list(counts), "connects": list(connects),
        "uv_counts": list(uv_counts), "uv_ids": list(uv_ids),
        "uvs": [[u, v] for u, v in zip(us, vs)],
        "rotate": list(cmds.getAttr(node + ".rotate")[0]),
        "scale": list(cmds.getAttr(node + ".scale")[0]),
        "pivot": cmds.xform(node, query=True, worldSpace=True, rotatePivot=True),
        "history": len(history),
        "smooth_preview": bool(cmds.getAttr(shape + ".displaySmoothMesh")),
        "materials": cmds.listConnections(shape, type="shadingEngine") or [],
    })
if len(shapes) > 300:
    notes.append("%d meshes in all; the first 300 were looked at" % len(shapes))
result = {"meshes": meshes, "notes": notes,
          "unit": cmds.currentUnit(query=True, linear=True),
          "up_axis": cmds.upAxis(query=True, axis=True)}
"""
