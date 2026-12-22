"""A stand-in for Maya's Python command port, for tests only.

It accepts one line per connection like ``commandPort(sourceType="python")``, runs it
in this process with a stub ``maya`` package, and closes a connection whose command
is longer than Maya's default buffer. It says nothing about how Maya's own commands
behave: that needs Maya.
"""

from __future__ import annotations

import socket
import sys
import threading
import types
from typing import Any

BUFFER = 4096


class FakeMaya:
    def __init__(self, *, mel_port: bool = False) -> None:
        self.mel_port = mel_port
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.nodes: list[str] = []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = int(self.sock.getsockname()[1])
        self._install()
        threading.Thread(target=self._serve, daemon=True).start()

    def close(self) -> None:
        self.sock.close()
        for name in ("maya", "maya.cmds", "maya.mel"):
            sys.modules.pop(name, None)

    def _install(self) -> None:
        maya, cmds, mel = (types.ModuleType(n) for n in ("maya", "maya.cmds", "maya.mel"))

        def record(name: str) -> Any:
            def command(*args: Any, **kwargs: Any) -> Any:
                self.calls.append((name, args, kwargs))
                return self._answer(name, args, kwargs)

            return command

        cmds.__getattr__ = record  # type: ignore[attr-defined]
        mel.eval = record("mel.eval")  # type: ignore[attr-defined]
        maya.cmds, maya.mel = cmds, mel  # type: ignore[attr-defined]
        sys.modules.update({"maya": maya, "maya.cmds": cmds, "maya.mel": mel})

    def _answer(self, name: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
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
            return "mesh"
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
