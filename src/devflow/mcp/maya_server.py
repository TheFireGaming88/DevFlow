"""``devflow mcp-server maya``: an MCP server that lets a task work in Maya.

Autodesk's own Maya MCP server (2027.3) reads the scene for Claude Code, but its
scripting tools need an MCP client that shows MCP Apps and do not work with Claude
Code in the terminal, which is what DevFlow drives. This server fills that gap:
every script is shown in DevFlow and runs only after the user approved it there.

Reading the scene and capturing the viewport run fixed code of DevFlow's own and
need no approval.
"""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import threading
from pathlib import Path
from typing import Any

from devflow.domain.enums import ActionCategory
from devflow.mcp import maya_port, mesh_check
from devflow.mcp.server import text
from devflow.policy.inline import InlineApprovals, Notify

MAX_CODE = 100_000
STATUS_TIMEOUT = 10.0  # shorter than the connection test's own limit (client.DEFAULT_TIMEOUT)

INSTRUCTIONS = (
    "Tools for the Maya session open on this computer. Look before you change: maya_status, "
    "maya_scene, maya_views. After each stage of a model look at it with maya_views, and before "
    "you call it finished pass maya_check. maya_run_script shows the script to the user in "
    "DevFlow and waits for their approval, so send complete scripts with a clear purpose, not "
    "many small ones. Each script is one undo step in Maya. Set a variable named `result` to "
    "return data. "
    "Never save, overwrite or close the scene unless the user asked for it."
)

_READ = {"readOnlyHint": True, "openWorldHint": False}
_WRITE = {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}

VIEWS = (
    "front", "back", "left", "right", "top", "bottom", "three_quarter", "three_quarter_back", "low",
)  # fmt: skip
DEFAULT_VIEWS = ("three_quarter", "front", "left", "three_quarter_back")

TOOLS: list[dict[str, Any]] = [
    {
        "name": "maya_status",
        "description": "Maya version, open scene, units, up axis, current frame and selection.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": _READ,
    },
    {
        "name": "maya_scene",
        "description": (
            "List transforms with their shapes, position, rotation, scale and mesh counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Name pattern, such as *wheel*"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
            },
        },
        "annotations": _READ,
    },
    {
        "name": "maya_capture",
        "description": "The active viewport as the user sees it, at the current frame.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "minimum": 64, "maximum": 1920},
                "height": {"type": "integer", "minimum": 64, "maximum": 1080},
            },
        },
        "annotations": _READ,
    },
    {
        "name": "maya_views",
        "description": (
            "Pictures of the model from several sides in one call, framed to fill the image. "
            "The user's own view stays as it was."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "objects": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "what to frame; every visible mesh when left out",
                },
                "views": {
                    "type": "array",
                    "items": {"enum": list(VIEWS)},
                    "description": f"{', '.join(DEFAULT_VIEWS)} when left out",
                },
                "style": {
                    "enum": ["shaded", "clay", "wire"],
                    "description": "shaded: with materials; clay: the form alone; wire: with edges",
                },
                "only": {"type": "boolean", "description": "hide everything else"},
                "size": {"type": "integer", "minimum": 256, "maximum": 1280, "default": 512},
            },
        },
        "annotations": _READ,
    },
    {
        "name": "maya_check",
        "description": (
            "Find faults in meshes: holes, wrong normals, n-gons, doubled vertices, UVs, "
            "transforms, history, names, raw edges, Roblox's triangle limit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"objects": {"type": "array", "items": {"type": "string"}}},
        },
        "annotations": _READ,
    },
    {
        "name": "maya_run_script",
        "description": (
            "Run a Python (maya.cmds as cmds) or MEL script in Maya after the user approved it "
            "in DevFlow. Returns what it printed, the value of `result`, or the error. Python "
            "scripts also have `shapes`: forms with planes and crisp edges, blades, armour plates, "
            "horns, wings, rows of locks, scales, spikes or crystals, soft skins, a painted "
            "texture with gradients, edge light and surface maps, a pose, effect meshes. The "
            "skills devflow-3d-modeling and devflow-vfx say how. `math` and FOLDER, the project's "
            "folder with forward slashes, are there too."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "purpose": {
                    "type": "string",
                    "description": "What the script changes, in one plain sentence for the user",
                },
                "code": {"type": "string"},
                "language": {"type": "string", "enum": ["python", "mel"], "default": "python"},
            },
            "required": ["purpose", "code"],
        },
        "annotations": _WRITE,
    },
]


def _names(args: dict[str, Any]) -> list[str]:
    value = args.get("objects") or []
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


class MayaTools:
    name = "devflow-maya"
    instructions = INSTRUCTIONS
    tools = TOOLS
    workers = 1  # Maya runs everything on its main thread anyway

    def __init__(
        self,
        asker: InlineApprovals,
        *,
        port: int = maya_port.DEFAULT_PORT,
        ask: bool = True,
        project: Path | None = None,
    ) -> None:
        self.asker = asker
        self.project = (project or Path.cwd()).resolve().as_posix()
        self.port = port
        self.ask = ask

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        if name == "maya_status":
            # Quick, or the connection test ends first and nobody learns the reason.
            return self._read(maya_port.STATUS, {}, timeout=STATUS_TIMEOUT)
        if name == "maya_scene":
            return self._read(
                maya_port.SCENE,
                {"pattern": str(args.get("pattern") or "*"), "limit": args.get("limit") or 200},
            )
        if name == "maya_capture":
            return self._capture(args)
        if name == "maya_views":
            return self._views(args)
        if name == "maya_check":
            found = maya_port.run(
                maya_port.MESHES, args={"objects": _names(args)}, undo=False, port=self.port
            )
            if not found.get("ok"):
                return text(str(found.get("error")), error=True)
            return text(mesh_check.summary(found.get("result") or {}))
        if name == "maya_run_script":
            return self._script(args, stop, notify)
        return text(f"unknown tool {name}", error=True)

    def _read(self, code: str, args: dict[str, Any], *, timeout: float = 60) -> dict[str, Any]:
        answer = maya_port.run(code, args=args, undo=False, port=self.port, timeout=timeout)
        if not answer.get("ok"):
            return text(str(answer.get("error")), error=True)
        return text(json.dumps(answer.get("result"), ensure_ascii=False, indent=1))

    def _capture(self, args: dict[str, Any]) -> dict[str, Any]:
        # Playblast on Windows wants both to be divisible by four.
        width = min(max(int(args.get("width") or 960), 64), 1920) // 4 * 4
        height = min(max(int(args.get("height") or 540), 64), 1080) // 4 * 4
        with tempfile.TemporaryDirectory(prefix="devflow-maya-") as tmp:
            path = Path(tmp) / "viewport.png"
            answer = maya_port.run(
                maya_port.CAPTURE,
                args={"path": path.as_posix(), "width": width, "height": height},
                undo=False,
                port=self.port,
                timeout=60,
            )
            if not answer.get("ok"):
                return text(str(answer.get("error")), error=True)
            if not path.is_file():
                return text("Maya reported no error but wrote no image", error=True)
            data = base64.b64encode(path.read_bytes()).decode("ascii")
        return {
            "content": [{"type": "image", "data": data, "mimeType": "image/png"}],
            "isError": False,
        }

    def _views(self, args: dict[str, Any]) -> dict[str, Any]:
        asked = args.get("views") or list(DEFAULT_VIEWS)
        if not isinstance(asked, list) or any(v not in VIEWS for v in asked):
            return text(f"views must be some of {', '.join(VIEWS)}", error=True)
        views = list(dict.fromkeys(asked))
        size = min(max(int(args.get("size") or 512), 256), 1280) // 4 * 4
        style = str(args.get("style") or "shaded")
        if style not in ("shaded", "clay", "wire"):
            return text("style must be shaded, clay or wire", error=True)
        with tempfile.TemporaryDirectory(prefix="devflow-maya-") as tmp:
            answer = maya_port.run(
                maya_port.VIEWS,
                args={
                    "folder": Path(tmp).as_posix(),
                    "objects": _names(args),
                    "views": views,
                    "style": style,
                    "only": bool(args.get("only")),
                    "width": size,
                    "height": size,
                },
                undo=False,
                port=self.port,
                timeout=120,
            )
            if not answer.get("ok"):
                return text(str(answer.get("error")), error=True)
            content: list[dict[str, Any]] = []
            for view in views:
                path = Path(tmp) / f"{view}.png"
                if path.is_file():
                    data = base64.b64encode(path.read_bytes()).decode("ascii")
                    content.append({"type": "image", "data": data, "mimeType": "image/png"})
        if len(content) < len(views):
            return text("Maya reported no error but did not write every image", error=True)
        content.append({"type": "text", "text": f"in this order: {', '.join(views)}"})
        return {"content": content, "isError": False}

    def _script(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        code = args.get("code")
        purpose = str(args.get("purpose") or "").strip()
        language = str(args.get("language") or "python")
        if not isinstance(code, str) or not code.strip():
            return text("code is empty", error=True)
        if len(code) > MAX_CODE:
            return text(f"the script is longer than {MAX_CODE} characters; split it", error=True)
        if language not in ("python", "mel"):
            return text("language must be python or mel", error=True)
        if self.ask:
            refused = self._wait_for_user(code, purpose, language, stop, notify)
            if refused is not None:
                return text(refused, error=True)
        notify("running in Maya")
        answer = maya_port.run(code, language=language, port=self.port, project=self.project)
        parts = [f"printed:\n{answer['stdout']}"] if answer.get("stdout") else []
        if not answer.get("ok"):
            return text("\n".join([*parts, f"error:\n{answer.get('error')}"]), error=True)
        if answer.get("result") is not None:
            parts.append("result: " + json.dumps(answer["result"], ensure_ascii=False)[:20_000])
        return text("\n".join(parts) or "done; the script printed nothing and set no `result`")

    def _wait_for_user(
        self, code: str, purpose: str, language: str, stop: threading.Event, notify: Notify
    ) -> str | None:
        """None once the user approved exactly this script, else why it does not run."""
        answer = self.asker.ask(
            ActionCategory.EXECUTE_UNTRUSTED_CODE,
            key="maya_run_script",
            target=f"Maya on {maya_port.HOST}:{self.port}",
            description=f"{purpose or 'no purpose given'}\n\n{code}",
            consequences=(
                "The script runs in your open Maya session with your permissions. It is one "
                "undo step, but files it writes or deletes do not come back with undo."
            ),
            remember_label="Allow every Maya script for the rest of this task",
            stop=stop,
            notify=notify,
            hint={
                "language": language,
                "sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
            },
        )
        if answer.allowed:
            return None
        if answer.refused:
            note = f" The user wrote: {answer.note}" if answer.note else ""
            return f"the user did not approve this script; it did not run.{note}"
        return (
            f"nobody answered within {self.asker.wait / 60:.0f} minutes, so the script did not "
            "run. Say in your summary that the change to Maya is still open."
        )
