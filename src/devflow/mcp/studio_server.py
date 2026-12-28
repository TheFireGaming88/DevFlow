"""``devflow mcp-server studio``: brings finished work into the open Roblox Studio place.

Studio's own MCP server edits scripts and runs Luau, but has no tool that takes a model or a
picture from this computer: a model then ends up typing mesh data into ModuleScripts. This
server turns files of the project into real assets and real MeshParts.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import struct
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from devflow.errors import ValidationError
from devflow.mcp import model_file
from devflow.mcp.server import text
from devflow.mcp.studio_link import WORK, Studio, StudioError
from devflow.orchestrator import luau_guard
from devflow.policy.inline import InlineApprovals, Notify
from devflow.policy.programs import STUDIO, Missing, ask_for
from devflow.repertoire.library import Library

MAX_PICTURE = 20 * 1024 * 1024
MAX_SOURCE = 190_000  # letters; a script holds under 200,000
KNOWN = "studio-assets.json"  # in the DevFlow home: what was stored for whom
# What a person has to do something about, and what DevFlow looks for meanwhile.
WAITS_FOR = ("silent", "nothing_open", "unpublished", "no_uploads")

GONE = (
    "The user chose to go on without this step in Roblox Studio. Keep the files in the project, do "
    "not type mesh or picture data into scripts instead, and say at the end what is still to do."
)
INSTRUCTIONS = (
    "Brings files of the project into the open Roblox Studio place as real assets. A model from "
    "Maya: shapes.save(...) to an OBJ in the project, then studio_import_model. A picture: "
    "studio_upload_images gives the address for ImageLabel, Decal, Texture, SurfaceAppearance. "
    "Never write mesh data, picture data or base64 into a script. When Studio is not there these "
    "tools ask the user and wait. After an import look at it with Studio's screen_capture."
)

_TEXT = {"type": "string"}
_THREE = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
_STUDIO = {"type": "string", "description": "only when several places are open"}
_READ = {"readOnlyHint": True, "openWorldHint": False}
_WRITE = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "studio_import_model",
        "description": (
            "Put an OBJ file of the project (with its MTL and PNG textures) into the open place "
            "as a Model of real, textured MeshParts, stored as assets of the game. Objects with a "
            "pivot or a parent become parts of their own, joined with Motor6D, and can be "
            "animated; all others become one part for each material; a skeleton from shapes.rig "
            "becomes Bones. The front (+Z in Maya) becomes "
            "Roblox's front. Importing the same name again replaces the model where it stands."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "the .obj, relative to the project"},
                "name": {"type": "string", "description": "of the Model; the file's name if not"},
                "into": {
                    "type": "string",
                    "description": "such as Workspace.Dinos or ReplicatedStorage.Models",
                },
                "position": {**_THREE, "description": "studs, where the model's ground point is"},
                "height": {"type": "number", "description": "studs; else one unit is one stud"},
                "rig": {"type": "string", "description": "the .json that shapes.rig wrote"},
                "separate": {"type": "boolean", "description": "every object its own part"},
                "collision": {"enum": ["Box", "Hull", "Default", "PreciseConvexDecomposition"]},
                "solid": {"type": "boolean", "description": "can be bumped into; yes if not said"},
                "studio_id": _STUDIO,
            },
            "required": ["file"],
        },
        "annotations": _WRITE,
    },
    {
        "name": "studio_upload_images",
        "description": (
            "Store PNG pictures as image assets of the game and give their rbxassetid addresses. "
            "`files` are of the project, or library:ID/path for a picture of a library item. "
            "`kit`: all pictures of a library item, whose addresses are also written into the "
            "ModuleScript ImageIds beside the kit in the place."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": _TEXT, "maxItems": 40},
                "kit": {"type": "string", "description": "id of a library item such as ui-kit"},
                "into": {"type": "string", "description": "where the kit is; ServerStorage if not"},
                "studio_id": _STUDIO,
            },
        },
        "annotations": _WRITE,
    },
    {
        "name": "studio_install_kit",
        "description": (
            "Put the Luau files of a library item into the place as ModuleScripts, in a folder "
            "with its name. Do this instead of copying their text through multi_edit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "of the library item, such as world-kit"},
                "into": {"type": "string", "description": "ServerStorage if not said"},
                "studio_id": _STUDIO,
            },
            "required": ["id"],
        },
        "annotations": _WRITE,
    },
    {
        "name": "studio_check",
        "description": (
            "Look through the open place for what gives unfinished work away: plain meshes, "
            "round studs, leftovers in the air, loose parts, a bare map, empty pictures, emoji "
            "as icons, text that does not fit, data in scripts, code a cheater can use. Before "
            "you call a game or a map finished use it in Edit, and in play on the Server (after "
            "the actions of the game were done once) and on the Client (the screen). It reads only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "where": {"enum": ["Edit", "Server", "Client"], "description": "Edit unless said"},
                "studio_id": _STUDIO,
            },
        },
        "annotations": _READ,
    },
    {
        "name": "studio_wait",
        "description": (
            "Use this when Roblox Studio stopped answering or no place is open: it asks the user "
            "to bring it back and returns when it answers. Never work around a missing Studio."
        ),
        "inputSchema": {"type": "object", "properties": {"studio_id": _STUDIO}},
        "annotations": _READ,
    },
]


class StudioTools:
    name = "devflow-studio"
    instructions = INSTRUCTIONS
    tools = TOOLS
    workers = 1  # one thing after the other in one place

    def __init__(
        self, asker: InlineApprovals, studio: Studio, *, project: Path, library: Library
    ) -> None:
        self.asker = asker
        self.studio = studio
        self.project = project.resolve()
        self.library = library
        self.file = library.home / KNOWN

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        """In a task a call that needs the user waits for them; what was stored so far is
        remembered, so that starting again costs nothing."""
        while True:
            try:
                return self._call(name, args, stop, notify)
            except StudioError as exc:
                if self.asker.task_id is None or exc.state not in WAITS_FOR:
                    raise
                asker = InlineApprovals(
                    self.asker.approvals,
                    task_id=self.asker.task_id,
                    session_id=self.asker.session_id,
                    wait=math.inf,
                    poll_seconds=self.asker.poll_seconds,
                )
                missing = Missing(STUDIO, exc.state, str(exc))
                # Whether uploads are allowed now, only the next one tells.
                back = None if exc.state == "no_uploads" else self._answers(exc.state)
                answer = ask_for(asker, missing, back=back, stop=stop, notify=notify)
                if not answer.allowed:
                    note = f" They wrote: {answer.note}" if answer.note else ""
                    return text(GONE + note, error=True)

    def _answers(self, state: str) -> Callable[[], bool]:
        def look() -> bool:
            try:
                self.studio.choose(None)
                place = self.studio.job("look")
            except StudioError:
                return False
            return state != "unpublished" or bool(place["gameId"])

        return look

    def _call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        if name not in {t["name"] for t in TOOLS}:
            return text(f"unknown tool {name}", error=True)
        place = self.studio.look(args.get("studio_id") or None)
        if name == "studio_check":
            return self._check(str(args.get("where") or "Edit"))
        if name == "studio_wait":
            return text(f"Roblox Studio answers; the open place is {place['place']}.")
        try:
            if name == "studio_install_kit":
                return self._install(args, notify)
            if not place["able"]:
                raise StudioError("update Roblox Studio: this version cannot store assets")
            if not place["gameId"]:
                raise StudioError("the open place is not published yet", "unpublished")
            store = _Store(self.studio, self.file, str(place["creator"]), stop, notify)
            if name == "studio_import_model":
                try:
                    return self._import(args, store, notify)
                except StudioError as exc:
                    if exc.state != "gone" or not store.used:
                        raise
                    notify("storing again what is no longer on Roblox")
                    store.forget()
                    return self._import(args, store, notify)
            return self._upload(args, store, notify)
        finally:
            with contextlib.suppress(StudioError):  # what is left is not saved with the place
                self.studio.job("clean")

    def _check(self, where: str) -> dict[str, Any]:
        said = self.studio.job("check", timeout=300, model=where)
        lines = list(said["measures"])
        for one in said["found"] or []:
            more = one["count"] - len(one["where"])
            rest = f" and {more} more" if more > 0 else ""
            lines.append(f"{one['count']} x {one['what']}: {'; '.join(one['where'])}{rest}")
        holes = _holes(said.get("scripts") or [])
        if holes:
            lines.append("Holes a cheater can use, or secrets players can read. Close each one:")
            lines += [f"- {hole.text}" for hole in holes[:20]]
        if not said["found"]:
            lines.append("nothing else stands out; look at screen_capture yourself all the same")
        return text("\n".join(lines))

    # --- a model ------------------------------------------------------------------------

    def _path(self, given: Any, suffix: str) -> Path:
        path = (self.project / str(given)).resolve()
        if not path.is_relative_to(self.project):
            raise ValidationError(f"{given} is outside the project")
        if path.suffix.lower() != suffix or not path.is_file():
            raise ValidationError(f"there is no {suffix} file {given} in the project")
        return path

    def _import(self, args: dict[str, Any], store: _Store, notify: Notify) -> dict[str, Any]:
        file = self._path(args.get("file"), ".obj")
        parts = model_file.read(file)
        rig = None
        if args.get("rig"):
            rig = model_file.rig_of(self._path(args["rig"], ".json"))
            if rig is None:
                raise ValidationError(f"{args['rig']} is not a file that shapes.rig wrote")
        objects = len(parts)
        if rig is None and not args.get("separate"):
            parts = model_file.united(parts)
        scale = 1.0
        if args.get("height"):
            heights = [p[1] for part in parts for p in part.points]
            scale = float(args["height"]) / max(max(heights) - min(heights), 1e-6)
        model_file.place(parts, scale=scale, turn=180)
        bones = model_file.bones(rig, scale=scale, turn=180) if rig else []
        skins = (rig or {}).get("skin") or {}
        name = str(args.get("name") or file.stem)[:50]
        # A picture that is missing is said before anything is uploaded.
        wanted = {p for part in parts for p in part.look.pictures.values()}
        for picture in wanted:
            if not picture.is_relative_to(self.project):
                raise ValidationError(f"{picture} is outside the project")
            check_picture(picture)
        addresses = {p: store.picture(p, f"{name} {p.stem}") for p in sorted(wanted)}
        built = []
        moving = bool(bones) or any(p.pivot is not None or p.parent for p in parts)
        for part in parts:
            skin = skins.get(part.shape) if bones else None
            address = store.mesh(part, f"{name} {part.name}", skin, bones)
            maps = {kind: addresses[p]["uri"] for kind, p in part.look.pictures.items()}
            clear = "colour" in maps and addresses[part.look.pictures["colour"]]["clear"] > 0.001
            glows = part.look.glow > 0.2 and "glow" not in maps
            pivot = part.pivot or part.centre
            built.append(
                {
                    "name": part.name,
                    "parent": part.parent,
                    "mesh": address,
                    "size": part.size,
                    "centre": part.centre,
                    "pivot": [a - b for a, b in zip(pivot, part.centre, strict=True)],
                    # A picture is multiplied with the colour.
                    "colour": (1, 1, 1) if "colour" in maps else part.look.colour,
                    "material": "Neon" if glows else "SmoothPlastic",
                    "maps": maps,
                    "clear": clear,
                    "bones": [
                        {
                            "name": b["name"],
                            "parent": b["parent"],
                            "near": [
                                x - y
                                for x, y in zip(
                                    b["at"],
                                    bones[b["parent"] - 1]["at"] if b["parent"] else part.centre,
                                    strict=True,
                                )
                            ],
                        }
                        for b in bones
                    ]
                    if skin
                    else [],
                }
            )
        notify(f"building {name}")
        position = args.get("position")
        done = self.studio.job(
            "build",
            {
                "name": name,
                "file": file.relative_to(self.project).as_posix(),
                "into": str(args.get("into") or "Workspace"),
                "at": position or (0, 0, 0),
                "moved": position is not None,
                "collision": str(args.get("collision") or "Default"),
                "solid": args.get("solid", True) is not False,
                "jointed": moving,
                "parts": built,
            },
            WORK,
        )
        low = [min(p.centre[i] - p.size[i] / 2 for p in parts) for i in range(3)]
        high = [max(p.centre[i] + p.size[i] / 2 for p in parts) for i in range(3)]
        size = " x ".join(f"{b - a:.1f}" for a, b in zip(low, high, strict=True))
        triangles = sum(len(p.triangles) for p in parts)
        said = [
            f"{done['path']}: {len(parts)} MeshPart(s), {triangles} triangles, {size} studs"
            + (", in the place of the old one" if done.get("replaced") else ""),
            f"The objects without a joint are one part for each material ({objects} objects)."
            if len(parts) < objects
            else "",
            "Nothing in it moves by itself. For legs, a jaw or a wheel: shapes.join(name, parts, "
            "pivot=, parent=) in Maya, save, import again."
            if objects > 5 and not moving
            else "",
            store.summary(),
            "Parts are joined with Motor6D at their pivots; the model is anchored by its root."
            if moving and not bones
            else f"It has {len(bones)} bones with the names of the rig."
            if bones
            else "",
            "Look at it with screen_capture. A new picture can take a moment to show.",
        ]
        return text("\n".join(line for line in said if line))

    # --- pictures and scripts -------------------------------------------------------------

    def _upload(self, args: dict[str, Any], store: _Store, notify: Notify) -> dict[str, Any]:
        wanted: dict[str, Path] = {}
        kit = str(args.get("kit") or "")
        if kit:
            entry = self.library.get(kit)
            for name in entry.item.files:
                if name.lower().endswith(".png"):
                    wanted[Path(name).stem] = entry.folder / name
            if not wanted:
                raise ValidationError(f"{kit} has no PNG pictures")
        for given in args.get("files") or []:
            wanted[str(given)] = self._picture(str(given))
        if not wanted:
            raise ValidationError("name files or a kit")
        for path in wanted.values():
            check_picture(path)
        found = {n: store.picture(p, p.stem)["uri"] for n, p in wanted.items()}
        lines = [f"{name}: {uri}" for name, uri in found.items()]
        if kit:
            own = {n: u for n, u in found.items() if n not in (args.get("files") or [])}
            source = "-- Written by DevFlow: the addresses of this kit's pictures in this game.\n"
            source += "return {\n"
            source += "".join(f"\t[{json.dumps(n)}] = {json.dumps(u)},\n" for n, u in own.items())
            done = self._modules(args, kit, [([], "ImageIds", source + "}\n")])
            lines.append(f"addresses in {done[0]}")
        return text("\n".join([*lines, store.summary()]))

    def _picture(self, given: str) -> Path:
        if not given.startswith("library:"):
            return self._path(given, ".png")
        item, _, name = given.removeprefix("library:").partition("/")
        entry = self.library.get(item)
        if name not in entry.item.files or not name.lower().endswith(".png"):
            raise ValidationError(f"the library item {item} has no picture {name}")
        return entry.folder / name

    def _install(self, args: dict[str, Any], notify: Notify) -> dict[str, Any]:
        entry = self.library.get(str(args.get("id") or ""))
        modules: list[tuple[list[str], str, str]] = []
        pictures = []
        for name in entry.item.files:
            path = Path(name)
            if path.suffix in (".luau", ".lua"):
                source = (entry.folder / name).read_text(encoding="utf-8")
                if len(source) > MAX_SOURCE:
                    raise ValidationError(f"{name} is too long for one script")
                modules.append((list(path.parent.parts), path.stem, source))
            elif path.suffix.lower() == ".png":
                pictures.append(name)
        if not modules:
            raise ValidationError(f"{entry.item.id} has no Luau files")
        notify(f"installing {entry.item.title}")
        lines = self._modules(args, entry.item.id, modules)
        if pictures:
            lines.append(
                f"Its {len(pictures)} picture(s) come with studio_upload_images(kit="
                f"{json.dumps(entry.item.id)}, into=...)."
            )
        return text("\n".join(lines))

    def _modules(
        self, args: dict[str, Any], kit: str, modules: list[tuple[list[str], str, str]]
    ) -> list[str]:
        """Write ModuleScripts into the kit's folder; one line for each."""
        folder = "".join(word[:1].upper() + word[1:] for word in kit.split("-"))
        into = str(args.get("into") or "ServerStorage").removesuffix(f".{folder}")
        given = [
            {"path": path, "name": name, "from": self.studio.send(source.encode("utf-8"))}
            for path, name, source in modules
        ]
        done = self.studio.job(
            "scripts", {"name": kit, "into": f"{into}.{folder}", "modules": given}, WORK
        )
        return [str(line) for line in done["modules"]]


class _Store:
    """Assets of one game's owner. What was stored once is used again."""

    def __init__(
        self, studio: Studio, file: Path, creator: str, stop: threading.Event, notify: Notify
    ) -> None:
        self.studio, self.file, self.creator = studio, file, creator
        self.stop, self.notify = stop, notify
        self.new = self.old = 0
        self.used: set[str] = set()  # what was stored before this call

    def summary(self) -> str:
        return f"{self.new} new asset(s) of {self.creator}, {self.old} already stored"

    def picture(self, path: Path, title: str) -> dict[str, Any]:
        data = path.read_bytes()
        key = f"image:{hashlib.sha256(data).hexdigest()}"
        return self._stored(key, path.name, "image", data, {"title": title})

    def mesh(
        self, part: model_file.Part, title: str, skin: Any, bones: list[dict[str, Any]]
    ) -> str:
        counts, data = model_file.packed(part, skin)
        given: dict[str, Any] = {"title": title, **counts}
        if skin:
            given["bones"] = [
                {**b, "at": [x - y for x, y in zip(b["at"], part.centre, strict=True)]}
                for b in bones
            ]
        about = json.dumps(given.get("bones"), sort_keys=True).encode()
        key = f"mesh:{hashlib.sha256(data + about).hexdigest()}"
        return str(self._stored(key, part.name, "mesh", data, given)["uri"])

    def _stored(
        self, key: str, name: str, job: str, data: bytes, given: dict[str, Any]
    ) -> dict[str, Any]:
        known = self._known()
        mine = known.get(self.creator) or {}
        if key in mine:
            self.old += 1
            self.used.add(key)
            return dict(mine[key])
        self.notify(f"storing {name}")
        while True:
            try:
                sent = self.studio.send(data)
                made = self.studio.job(job, {**given, "name": sent}, WORK)
                break
            except StudioError as exc:
                if exc.state != "slow":
                    raise StudioError(f"{name}: {exc}", exc.state) from exc
                self.notify(f"Roblox asks to wait before the next upload ({name})")
                if self.stop.wait(min(max(exc.after or 20.0, 1.0), 120.0)):
                    raise
        made = {"uri": str(made["uri"]), "clear": float(made.get("clear") or 0)}
        known = self._known()  # another task may have stored something meanwhile
        known.setdefault(self.creator, {})[key] = made
        self._keep(known)
        self.new += 1
        return made

    def forget(self) -> None:
        """What this call took as stored is not on Roblox any more."""
        known = self._known()
        for key in self.used:
            known.get(self.creator, {}).pop(key, None)
        self._keep(known)
        self.old, self.used = 0, set()

    def _keep(self, known: dict[str, Any]) -> None:
        new = self.file.with_suffix(".new")
        new.write_text(json.dumps(known, indent=1), encoding="utf-8")
        os.replace(new, self.file)

    def _known(self) -> dict[str, Any]:
        try:
            found = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return found if isinstance(found, dict) else {}


def _holes(scripts: list[dict[str, Any]]) -> list[luau_guard.Finding]:
    found = []
    for script in scripts:
        numbers = [int(n) for n, _ in script["lines"]]
        for hole in luau_guard.check(script["place"], "\n".join(t for _, t in script["lines"])):
            found.append(replace(hole, line=numbers[hole.line - 1]))
    return found


def check_picture(path: Path) -> None:
    """Say now what Luau would only find out after the whole way."""
    if not path.is_file():
        raise ValidationError(f"the picture {path.name} is not there ({path})")
    if path.stat().st_size > MAX_PICTURE:
        raise ValidationError(f"{path.name} is larger than {MAX_PICTURE // 1024 // 1024} MB")
    with path.open("rb") as file:
        head = file.read(29)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or len(head) < 29:
        raise ValidationError(f"{path.name} is not a PNG picture")
    wide, high = struct.unpack(">2I", head[16:24])
    if head[28]:
        raise ValidationError(f"{path.name} is interlaced; save it without")
    if max(wide, high) > 2048:
        raise ValidationError(f"{path.name} is {wide} x {high}; at most 2048 on a side")
