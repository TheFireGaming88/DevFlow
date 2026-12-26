"""``devflow mcp-server maya``: an MCP server that lets a task work in Maya.

Autodesk's own Maya MCP server (2027.3) reads the scene for Claude Code, but its
scripting tools need an MCP client that shows MCP Apps and do not work with Claude
Code in the terminal, which is what DevFlow drives. This server fills that gap:
every script is shown in DevFlow and runs only after the user approved it there.

Reading the scene, looking commands up and capturing the viewport run fixed code of
DevFlow's own and need no approval.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import tempfile
import threading
from pathlib import Path
from typing import Any

from devflow.domain.enums import ActionCategory
from devflow.errors import DevFlowError
from devflow.mcp import maya_file, maya_jobs, maya_port, mesh_check, polyhaven
from devflow.mcp.server import text
from devflow.policy.inline import InlineApprovals, Notify
from devflow.policy.programs import MAYA, Missing, ask_for

MAX_CODE = 100_000
STATUS_TIMEOUT = 10.0  # shorter than the connection test's own limit (client.DEFAULT_TIMEOUT)

GONE = (
    "Maya does not answer, and the user chose to go on without it. Do what can be done without it, "
    "build no models out of parts or scripts in its place, and say at the end what is still to do."
)

INSTRUCTIONS = (
    "Tools for the Maya session open on this computer. Look before you change: maya_status, "
    "maya_scene, maya_views. Never guess a flag or an attribute: maya_help reads them from this "
    "very Maya. After each stage of a model look at it with maya_views, and before "
    "you call it finished pass maya_check. maya_run_script shows the script to the user in "
    "DevFlow and waits for their approval, so send complete scripts with a clear purpose, not "
    "many small ones. Keep a long script, such as a model, as a file in the project and run it "
    "with `file`: a change is then an edit of the file, not the whole script again. Each script "
    "is one undo step in Maya. Set a variable named `result` to return data. "
    "Never save, overwrite or close the scene unless the user asked for it."
)

_READ = {"readOnlyHint": True, "openWorldHint": False}
_WRITE = {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}
_NAMES = {"type": "array", "items": {"type": "string"}}

VIEWS = (
    "front", "back", "left", "right", "top", "bottom", "three_quarter", "three_quarter_back", "low",
)  # fmt: skip
DEFAULT_VIEWS = ("three_quarter", "front", "left", "three_quarter_back")
STYLES = ("shaded", "clay", "wire", "xray", "flat", "lit")
MAX_FRAMES = 16
SHEET = 1536  # the widest sheet of frames: larger pictures are made smaller for the model
MAX_DETAIL = 10
PICTURES = 4  # small pictures that come with a search for assets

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
            "List transforms with their shapes, position, rotation, scale and mesh counts. With "
            "`detail` everything about a few: size, history, materials and their picture files, "
            "skin and joints, blend shapes, keys. With `file` what is in a scene that is not open."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "a name, or such as *wheel*"},
                "detail": {"type": "boolean"},
                "file": {"type": "string", "description": "a .ma file of the project"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
            },
        },
        "annotations": _READ,
    },
    {
        "name": "maya_help",
        "description": (
            "What this Maya knows, before you write it: a command gives its flags, a node type "
            "its attributes with type, choices, default and range, `node.word` only the "
            "attributes with that word, anything else a search in all command and node names."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "names": {
                    **_NAMES,
                    "maxItems": 8,
                    "description": "such as polyBevel3, standardSurface.coat, bevel",
                }
            },
            "required": ["names"],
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
            "Pictures of the model from several sides in one call, framed to fill the image. With "
            "`frames` each side is one sheet with that many moments of the animation, so that you "
            "can judge the movement. The user's own view stays as it was."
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
                    "enum": list(STYLES),
                    "description": "shaded: with materials; clay: the form alone; wire: with "
                    "edges; xray: see through, with joints and curves; flat: colours without "
                    "light; lit: the scene's own lights and shadows",
                },
                "frames": {"type": "integer", "minimum": 2, "maximum": MAX_FRAMES},
                "start": {"type": "number", "description": "first frame; playback range if not"},
                "end": {"type": "number"},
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
            "properties": {"objects": _NAMES},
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
                "file": {
                    "type": "string",
                    "description": "Instead of code: a .py file of the project, such as a model's "
                    "script. Change the file and run it again; never send a long script twice",
                },
                "language": {"type": "string", "enum": ["python", "mel"], "default": "python"},
            },
            "required": ["purpose"],
        },
        "annotations": _WRITE,
    },
    {
        "name": "maya_find_asset",
        "description": (
            "Search Poly Haven's free CC0 library: realistic surfaces, models and skies (HDRI). "
            "Gives ids, sizes and small pictures of the best."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "words": {"type": "string", "description": "in English, such as mossy rock"},
                "kind": {"enum": list(polyhaven.KINDS)},
            },
            "required": ["words", "kind"],
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": True},
    },
    {
        "name": "maya_add_asset",
        "description": (
            "Download a Poly Haven asset into the project and put it into the scene with its "
            "material connected, after the user approved it. A surface goes on `objects`; of a "
            "model the finest level that Roblox takes stays."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "size": {"enum": list(polyhaven.SIZES), "description": "of pictures; 1k if not"},
                "objects": _NAMES,
            },
            "required": ["id"],
        },
        "annotations": {**_WRITE, "openWorldHint": True},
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
        haven: polyhaven.PolyHaven | None = None,
    ) -> None:
        self.asker = asker
        self.haven = haven or polyhaven.PolyHaven()
        self.project = (project or Path.cwd()).resolve().as_posix()
        self.port = port
        self.ask = ask

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        """In a task a call that finds Maya closed waits until the user has it back: the model
        would build something poorer in its place. The connection test only gets the reason."""
        while True:
            try:
                return self._call(name, args, stop, notify)
            except maya_port.MayaError as exc:
                if self.asker.task_id is None or exc.state != "silent":
                    raise
                asker = InlineApprovals(
                    self.asker.approvals,
                    task_id=self.asker.task_id,
                    session_id=self.asker.session_id,
                    wait=math.inf,
                    poll_seconds=self.asker.poll_seconds,
                )
                missing = Missing(MAYA, "silent", str(exc))
                answer = ask_for(asker, missing, back=self._answers, stop=stop, notify=notify)
                if not answer.allowed:
                    note = f" They wrote: {answer.note}" if answer.note else ""
                    return text(GONE + note, error=True)

    def _answers(self) -> bool:
        try:
            maya_port.run(maya_port.STATUS, undo=False, port=self.port, timeout=STATUS_TIMEOUT)
        except maya_port.MayaError:
            return False
        return True

    def _call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        if name == "maya_status":
            # Quick, or the connection test ends first and nobody learns the reason.
            return self._read(maya_port.STATUS, {}, timeout=STATUS_TIMEOUT)
        if name == "maya_scene":
            return self._scene(args)
        if name == "maya_help":
            asked = [str(n) for n in args.get("names") or [] if str(n).strip()]
            if not asked:
                return text("names is empty", error=True)
            return self._read(maya_jobs.HELP, {"names": asked})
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
        if name == "maya_find_asset":
            return self._find_asset(args)
        if name == "maya_add_asset":
            return self._add_asset(args, stop, notify)
        return text(f"unknown tool {name}", error=True)

    def _read(self, code: str, args: dict[str, Any], *, timeout: float = 60) -> dict[str, Any]:
        answer = maya_port.run(code, args=args, undo=False, port=self.port, timeout=timeout)
        if not answer.get("ok"):
            return text(str(answer.get("error")), error=True)
        found = answer.get("result")
        return text(
            found if isinstance(found, str) else json.dumps(found, ensure_ascii=False, indent=1)
        )

    def _scene(self, args: dict[str, Any]) -> dict[str, Any]:
        limit = min(max(int(args.get("limit") or 200), 1), 1000)
        if args.get("file"):
            path = (Path(self.project) / str(args["file"])).resolve()
            if not path.is_relative_to(self.project) or not path.is_file():
                return text(f"there is no file {args['file']} in the project", error=True)
            return text(json.dumps(maya_file.read(path, limit=limit), ensure_ascii=False, indent=1))
        pattern = str(args.get("pattern") or "*")
        if args.get("detail"):
            return self._read(
                maya_jobs.DETAIL, {"pattern": pattern, "limit": min(limit, MAX_DETAIL)}
            )
        return self._read(maya_port.SCENE, {"pattern": pattern, "limit": limit})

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
        frames = min(max(int(args.get("frames") or 0), 0), MAX_FRAMES)
        asked = args.get("views") or list(DEFAULT_VIEWS[:1] if frames else DEFAULT_VIEWS)
        if not isinstance(asked, list) or any(v not in VIEWS for v in asked):
            return text(f"views must be some of {', '.join(VIEWS)}", error=True)
        views = list(dict.fromkeys(asked))
        most = SHEET // min(frames, 4) if frames else 1280
        size = min(max(int(args.get("size") or 512), 256), most) // 4 * 4
        style = str(args.get("style") or "shaded")
        if style not in STYLES:
            return text(f"style must be one of {', '.join(STYLES)}", error=True)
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
                    "frames": frames,
                    "start": args.get("start"),
                    "end": args.get("end"),
                },
                undo=False,
                port=self.port,
                timeout=120 + 10 * frames * len(views),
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
        seen = answer.get("result") or {}
        said = [f"in this order: {', '.join(views)}", *seen.get("notes", [])]
        if frames:
            times = ", ".join(f"{t:g}" for t in seen.get("times", []))
            said.insert(1, f"each with the frames {times}, from left to right and down")
        content.append({"type": "text", "text": "; ".join(said)})
        return {"content": content, "isError": False}

    def _script(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        code = args.get("code")
        purpose = str(args.get("purpose") or "").strip()
        language = str(args.get("language") or "python")
        if args.get("file"):
            path = (Path(self.project) / str(args["file"])).resolve()
            if (
                not path.is_relative_to(Path(self.project).resolve())
                or path.suffix != ".py"
                or not path.is_file()
            ):
                return text(f"there is no Python file {args['file']} in the project", error=True)
            code, language = path.read_text(encoding="utf-8"), "python"
        if not isinstance(code, str) or not code.strip():
            return text("give code, or file: a .py file of the project", error=True)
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

    def _find_asset(self, args: dict[str, Any]) -> dict[str, Any]:
        found = self.haven.search(str(args.get("words") or ""), str(args.get("kind") or ""))
        if not found:
            return text("nothing fits these words in this kind; try others", error=True)
        content: list[dict[str, Any]] = []
        shown: list[str] = []
        for one in found:
            url = one.pop("picture")
            data = self.haven.picture(url) if url and len(shown) < PICTURES else None
            if data and data[8:12] == b"WEBP":
                shown.append(one["id"])
                picture = base64.b64encode(data).decode("ascii")
                content.append({"type": "image", "data": picture, "mimeType": "image/webp"})
        said = [f"{polyhaven.CREDIT}. The pictures show: {', '.join(shown) or 'none'}."]
        if args.get("kind") == "models":
            said.append(
                f"Roblox takes {mesh_check.ROBLOX_TRIANGLES:,} triangles in one mesh, and a "
                "polygon with four sides is two."
            )
        said.append(json.dumps(found, ensure_ascii=False, indent=1))
        content.append({"type": "text", "text": "\n".join(said)})
        return {"content": content, "isError": False}

    def _add_asset(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        size = str(args.get("size") or "1k")
        if size not in polyhaven.SIZES:
            return text(f"size must be one of {', '.join(polyhaven.SIZES)}", error=True)
        asset = self.haven.asset(str(args.get("id") or ""), size)
        objects = _names(args) if asset.kind == "textures" else []
        if self.ask:
            answer = self.asker.ask(
                ActionCategory.INSTALL_CAPABILITY,
                key="maya_add_asset",
                target=f"{asset.title} from Poly Haven",
                description=(
                    f"Download {asset.title} ({asset.kind}, {len(asset.parts)} files, "
                    f"{asset.size / 1_000_000:.1f} MB) into {asset.folder} of the project and put "
                    f"it into the open Maya scene{' on ' + ', '.join(objects) if objects else ''}. "
                    f"{polyhaven.CREDIT}: https://polyhaven.com/a/{asset.id}"
                ),
                consequences=(
                    "The scene changes in one undo step. The files stay in the project until you "
                    "delete them."
                ),
                remember_label="Allow every asset from Poly Haven for the rest of this task",
                stop=stop,
                notify=notify,
            )
            if not answer.allowed:
                return text(
                    "the user did not approve this download"
                    if answer.refused
                    else "nobody answered, so nothing was downloaded",
                    error=True,
                )
        self.haven.download(asset, Path(self.project), stop, notify)
        notify("putting it into Maya")
        done = maya_port.run(
            maya_jobs.IMPORT,
            args={
                "asset": {
                    "id": asset.id,
                    "kind": asset.kind,
                    "folder": asset.folder,
                    "main": asset.main,
                    "maps": asset.maps,
                },
                "objects": objects,
                "most": mesh_check.ROBLOX_TRIANGLES,
            },
            port=self.port,
            project=self.project,
        )
        if not done.get("ok"):
            raise DevFlowError(
                f"{asset.title} is in {asset.folder}, but Maya could not take it:\n"
                f"{done.get('error')}"
            )
        said = {**(done.get("result") or {}), "files": asset.folder}
        if "metres" in asset.about:
            said["real_size_in_metres"] = asset.about["metres"]
        return text(f"{polyhaven.CREDIT}.\n{json.dumps(said, ensure_ascii=False, indent=1)}")
