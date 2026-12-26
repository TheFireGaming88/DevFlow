"""A scene in memory that stands in for Maya: enough of ``maya.cmds`` and ``maya.api`` to run
the scripts of the guides through the real functions of maya_shapes, and to look at what
they made. It does not show that Maya itself takes the calls."""

from __future__ import annotations

import fnmatch
import re
import sys
import types
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from devflow.mcp import maya_shapes


class Scene:
    def __init__(self) -> None:
        self.meshes: dict[str, dict[str, Any]] = {}
        self.attributes: dict[str, Any] = {}
        self.links: dict[str, str] = {}
        self.kinds: dict[str, str] = {}
        self.groups: dict[str, list[str]] = {}
        self.sets: dict[str, str] = {}
        self.pivots: dict[str, tuple[float, ...]] = {}
        self.count = 0

    # --- maya.cmds -------------------------------------------------------------------

    def undoInfo(self, **k: Any) -> bool:
        return True

    def objExists(self, name: str) -> bool:
        name = name.rpartition("|")[2].partition(".")[0]
        return name in self.meshes or name in self.kinds or name in self.groups

    def free_name(self, name: str) -> str:
        """Taken, by a material too: it gets a number, as in Maya."""
        while self.objExists(name):
            stem = name.rstrip("0123456789")
            name = f"{stem}{int(name[len(stem) :] or 0) + 1}"
        return name

    def duplicate(self, source: str, **k: Any) -> list[str]:
        name = self.free_name(k["name"])
        self.meshes[name] = dict(self.meshes[source.strip("|")])
        self.attributes.pop(name + ".devflowModel", None)
        return [name]

    def addAttr(self, name: str, longName: str, dataType: str) -> None:
        assert dataType == "string"
        self.attributes[f"{name}.{longName}"] = ""

    def delete(self, names: Any, constructionHistory: bool = False) -> None:
        if not constructionHistory:
            for name in [names] if isinstance(names, str) else names:
                for one in self.under(name.strip("|")):  # all below it goes too, as in Maya
                    self.meshes.pop(one, None)
                    self.pivots.pop(one, None)
                    self.groups.pop(one, None)
                    self.free(one)

    def set_(self, *names: str, edit: bool = False, forceElement: str = "", **k: Any) -> None:
        if edit:
            for name in names:
                self.sets[name] = forceElement
        else:
            self.kinds[k["name"]] = "shadingEngine"

    def polySoftEdge(self, name: Any, angle: float = 30, **k: Any) -> None:
        if isinstance(name, str):  # edges alone: the tips, which _soft_normals knows by itself
            self.meshes[name]["soft"] = angle

    def polyListComponentConversion(self, names: list[str], **k: Any) -> list[str]:
        assert k == {"fromVertex": True, "toEdge": True}
        return [n.replace(".vtx[", ".e[") for n in names]

    def polyAutoProjection(self, *a: Any, **k: Any) -> None: ...
    def select(self, *a: Any, **k: Any) -> None: ...
    def makeIdentity(self, *a: Any, **k: Any) -> None: ...

    def shadingNode(self, kind: str, **k: Any) -> str:
        name = self.free_name(k["name"])
        self.kinds[name] = kind
        self.attributes[name + ".emission"] = 0
        return name

    def rename(self, old: str, new: str) -> str:
        """Of a shader only."""
        self.kinds[new] = self.kinds.pop(old)
        for held in (self.attributes, self.links):
            for key in [k for k in held if k.startswith(old + ".")]:
                held[new + key[len(old) :]] = held.pop(key)
        self.links = {k: new if v == old else v for k, v in self.links.items()}
        return new

    def setAttr(self, name: str, *value: Any, **k: Any) -> None:
        self.attributes[name] = [value] if len(value) == 3 else value[0]

    def getAttr(self, name: str) -> Any:
        return self.attributes[name]

    def connectAttr(self, source: str, target: str, **k: Any) -> None:
        self.links[target] = source.split(".")[0]

    def listConnections(self, name: str, type: str = "", **k: Any) -> list[str]:
        if type == "shadingEngine":
            return [self.sets[name.strip("|").removesuffix("Shape")]]
        return [self.links[name]] if name in self.links else []

    def nodeType(self, name: str) -> str:
        return self.kinds.get(name, "mesh")

    def ls(self, *patterns: str, **k: Any) -> list[str]:
        if k.get("objectsOnly"):  # who has this attribute
            return [n for n in self.meshes if n + patterns[0][1:] in self.attributes]
        return [n for n in self.meshes if any(fnmatch.fnmatchcase(n, p) for p in patterns)]

    def listRelatives(self, name: str, **k: Any) -> list[str]:
        name = name.strip("|")
        if k.get("shapes"):
            return [name + "Shape"] if name in self.meshes else []
        if k.get("parent"):
            return [g for g, members in self.groups.items() if name in members]
        return self.under(name)[1:] if k.get("allDescendents") else list(self.groups.get(name, []))

    def free(self, name: str) -> None:
        for members in self.groups.values():
            if name in members:
                members.remove(name)

    def parent(self, name: str, group: str = "", world: bool = False) -> list[str]:
        name = name.rpartition("|")[2]
        self.free(name)
        if not world:
            self.groups.setdefault(group.rpartition("|")[2], []).append(name)
        return [name]

    def group(self, names: list[str], name: str) -> str:
        self.groups[name] = list(names)
        return name

    def under(self, name: str) -> list[str]:
        return [name, *(n for one in self.groups.get(name, []) for n in self.under(one))]

    def upAxis(self, **k: Any) -> str:
        return "y"

    def exactWorldBoundingBox(self, name: str) -> list[float]:
        points = [p for n in self.under(name) if n in self.meshes for p in self.meshes[n]["points"]]
        return [f(p[i] for p in points) for f in (min, max) for i in range(3)]

    def xform(self, name: str, query: bool = False, **k: Any) -> Any:
        if query:
            return list(self.pivots.get(name.strip("|"), (0, 0, 0)))
        if "pivots" in k:
            self.pivots[name.strip("|")] = tuple(k["pivots"])[:3]
            return None
        if found := re.fullmatch(r"(.+)\.vtx\[(\d+)\]", name):
            mesh = self.meshes[found[1]]
            mesh["points"] = list(mesh["points"])
            mesh["points"][int(found[2])] = tuple(k["translation"])
        return None


@contextmanager
def scene() -> Iterator[Scene]:
    """``import maya.cmds`` and ``maya.api.OpenMaya`` reach the scene inside this block."""
    now = Scene()
    maya_shapes._model = ""  # in Maya each script gets the shapes anew

    class Mesh:
        def __init__(self, path: Any = None) -> None:
            self.name = path

        def create(self, points: Any, counts: list[int], connects: list[int]) -> str:
            now.count += 1
            self.name = f"raw{now.count}"
            faces, at = [], 0
            for count in counts:
                faces.append(connects[at : at + count])
                at += count
            now.meshes[self.name] = {"points": points, "faces": faces, "uvs": None}
            return self.name

        def setUVs(self, across: list[float], up: list[float]) -> None:
            now.meshes[self.name]["uvs"] = (across, up)

        def assignUVs(self, counts: list[int], numbers: list[int]) -> None:
            now.meshes[self.name]["ids"] = numbers

        def getUVs(self) -> Any:
            return now.meshes[self.name]["uvs"] or ([], [])

        def getAssignedUVs(self) -> Any:
            mesh = now.meshes[self.name]
            return [len(f) for f in mesh["faces"]], mesh["ids"] if mesh["uvs"] else []

        def getVertices(self) -> Any:
            faces = now.meshes[self.name]["faces"]
            return [len(f) for f in faces], [v for f in faces for v in f]

        def getNormals(self, space: Any) -> Any:
            mesh = now.meshes[self.name]
            every = maya_shapes._soft_normals(mesh["points"], mesh["faces"], mesh.get("soft", 30))
            return [n for corners in every for n in corners]

        def getNormalIds(self) -> Any:
            counts = [len(f) for f in now.meshes[self.name]["faces"]]
            return counts, list(range(sum(counts)))

        def getPoints(self, space: Any) -> Any:
            return [Point(*p) for p in now.meshes[self.name]["points"]]

    class Point(tuple[float, float, float]):
        def __new__(cls, *p: float) -> Any:
            return super().__new__(cls, p)

        x, y, z = (property(lambda self, i=i: self[i]) for i in range(3))

    class Chosen:
        def add(self, name: str) -> None:
            self.name = name.strip("|")

        def getDagPath(self, number: int) -> Any:
            return self

        def extendToShape(self) -> None: ...

        def __str__(self) -> str:
            return self.name

    class Named(Mesh):
        def __init__(self, path: Any = None) -> None:
            super().__init__(str(path) if path is not None else None)

        def fullPathName(self) -> str:
            return "|" + str(self.name)

    om = types.ModuleType("maya.api.OpenMaya")
    om.__dict__.update(
        MFnMesh=Named, MFnDagNode=Named, MPoint=Point, MPointArray=list, MSelectionList=Chosen,
        MSpace=types.SimpleNamespace(kWorld=4),
    )  # fmt: skip
    cmds = types.ModuleType("maya.cmds")
    for name in dir(now):
        if not name.startswith("_") and callable(getattr(now, name)):
            setattr(cmds, name.rstrip("_"), getattr(now, name))
    cmds.__dict__["sets"] = now.set_
    maya, api = types.ModuleType("maya"), types.ModuleType("maya.api")
    mel = types.ModuleType("maya.mel")
    mel.__dict__["eval"] = lambda line: None
    maya.__dict__.update(cmds=cmds, api=api, mel=mel)
    api.__dict__["OpenMaya"] = om
    added = {"maya": maya, "maya.cmds": cmds, "maya.mel": mel, "maya.api": api}
    added["maya.api.OpenMaya"] = om
    before = {k: sys.modules.get(k) for k in added}
    sys.modules.update(added)
    try:
        yield now
    finally:
        for key, module in before.items():
            if module is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = module
