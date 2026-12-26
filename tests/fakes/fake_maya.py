"""A stand-in for Maya's Python command port, for tests only.

It accepts one line per connection like ``commandPort(sourceType="python")``, runs it
in this process with a stub ``maya`` package, and closes a connection whose command
is longer than Maya's default buffer. It says nothing about how Maya's own commands
behave: that needs Maya.
"""

from __future__ import annotations

import contextlib
import socket
import sys
import threading
import types
from typing import Any

BUFFER = 4096


class _Path(str):
    def extendToShape(self) -> None: ...


class _Selection:
    def add(self, name: str) -> None:
        self.name = name

    def getDagPath(self, index: int) -> str:
        return _Path(self.name)


class _Mesh:
    """What OpenMaya's MFnMesh hands over, for one mesh given as plain lists."""

    def __init__(self, mesh: dict[str, Any]) -> None:
        self.mesh = mesh
        self.numPolygons = len(mesh["faces"])

    def getVertices(self) -> tuple[list[int], list[int]]:
        faces = self.mesh["faces"]
        return [len(f) for f in faces], [v for f in faces for v in f]

    def getPoints(self, space: int) -> list[Any]:
        return [types.SimpleNamespace(x=x, y=y, z=z) for x, y, z in self.mesh["points"]]

    def create(self, points: list[Any], counts: list[int], connects: list[int]) -> Any:
        rest = iter(connects)
        faces = [[next(rest) for _ in range(count)] for count in counts]
        self.mesh.update(points=points, faces=faces, uvs=[])
        return types.SimpleNamespace(fullPathName=lambda: "|polySurface1")

    def numUVs(self) -> int:
        return len(self.mesh["uvs"])


class FakeMaya:
    def __init__(self, *, mel_port: bool = False, port: int = 0) -> None:
        self.mel_port = mel_port
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.nodes: list[str] = []
        self.view: dict[str, Any] = {"camera": "persp", "grid": True, "viewSelected": False}
        self.mesh: dict[str, Any] = {"points": [], "faces": [], "uvs": []}
        self.sock = socket.create_server(("127.0.0.1", port))
        self.port = int(self.sock.getsockname()[1])
        self._install()
        threading.Thread(target=self._serve, daemon=True).start()

    def close(self) -> None:
        # On Linux a thread that waits in accept() keeps a closed socket alive.
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()
        for name in ("maya", "maya.cmds", "maya.mel", "maya.api", "maya.api.OpenMaya"):
            sys.modules.pop(name, None)

    def _install(self) -> None:
        maya, cmds, mel = (types.ModuleType(n) for n in ("maya", "maya.cmds", "maya.mel"))

        def record(name: str) -> Any:
            def command(*args: Any, **kwargs: Any) -> Any:
                self.calls.append((name, args, kwargs))
                return self._answer(name, args, kwargs)

            return command

        api, om = types.ModuleType("maya.api"), types.ModuleType("maya.api.OpenMaya")
        om.MSelectionList = _Selection  # type: ignore[attr-defined]
        om.MFnMesh = lambda *name: _Mesh(self.mesh)  # type: ignore[attr-defined]
        om.MPointArray = list  # type: ignore[attr-defined]
        om.MPoint = lambda *p: p  # type: ignore[attr-defined]
        om.MFnDagNode = lambda made: made  # type: ignore[attr-defined]
        om.MSpace = types.SimpleNamespace(kWorld=4)  # type: ignore[attr-defined]
        api.OpenMaya, maya.api = om, api  # type: ignore[attr-defined]
        cmds.__getattr__ = record  # type: ignore[attr-defined]
        mel.eval = record("mel.eval")  # type: ignore[attr-defined]
        maya.cmds, maya.mel = cmds, mel  # type: ignore[attr-defined]
        sys.modules.update({"maya": maya, "maya.cmds": cmds, "maya.mel": mel})
        sys.modules.update({"maya.api": api, "maya.api.OpenMaya": om})

    def _answer(self, name: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        if name == "getPanel":
            if kwargs.get("withFocus"):
                return "scriptEditorPanel1"
            if kwargs.get("visiblePanels"):
                return ["outlinerPanel1", "modelPanel4"]
            return "modelPanel" if kwargs["typeOf"] == "modelPanel4" else "other"
        if name == "modelEditor":
            flags = {k: v for k, v in kwargs.items() if k not in ("query", "edit")}
            if kwargs.get("query"):
                return self.view.get(next(iter(flags)))
            self.view.update(flags)
            return None
        if name == "exactWorldBoundingBox":
            return [-1.0, 0.0, -1.0, 1.0, 4.0, 1.0]
        if name == "undoInfo":
            return True if kwargs.get("query") else None
        if name in ("group", "shadingNode"):
            return kwargs["name"]
        if name == "duplicate":
            self.nodes.append(kwargs["name"])
            return [kwargs["name"]]
        if name == "camera":
            return 39.6 if kwargs.get("query") else ["camera1", "cameraShape1"]
        if name == "parent":
            return [args[0]]
        if name == "objExists":
            return args[0] in (*self.nodes, "devflow_view")
        if name == "xform":
            return [0.0, 0.0, 0.0]
        if name == "listHistory":
            return ["polyCube1", "groupId1"]
        if name == "listConnections":
            return ["initialShadingGroup"]
        if name == "about":
            return "2027"
        if name == "file":
            return "C:/scenes/car.mb" if kwargs.get("sceneName") else False
        if name == "currentUnit":
            return "cm"
        if name == "upAxis":
            return "y"
        if name == "currentTime":
            return 1.0
        if name == "ls":
            return [] if kwargs.get("selection") else list(self.nodes)
        if name == "listRelatives":
            return [f"{args[0]}|shape"]
        if name == "nodeType":
            return "groupId" if args and "groupId" in args[0] else "mesh"
        if name == "getAttr":
            return [(0.0, 1.0, 2.0)]
        if name == "polyEvaluate":
            return {"vertex": 8, "face": 6, "triangle": 12}
        if name == "polySphere":
            self.nodes.append("|" + kwargs.get("name", "pSphere1"))
            return [self.nodes[-1].strip("|"), "polySphere1"]
        if name == "playblast":
            with open(kwargs["completeFilename"], "wb") as fh:
                fh.write(b"\x89PNG fake")
            return kwargs["completeFilename"]
        return None

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                data = conn.recv(BUFFER * 4)
                if len(data) > BUFFER:
                    continue  # Maya closes the connection
                if self.mel_port:
                    conn.sendall(b"Error: Syntax error \n\0")
                    continue
                exec(data.decode("utf-8"), {})
                conn.sendall(b"None\n\0")
