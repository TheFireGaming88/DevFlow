"""What is in a Maya ASCII file, read as text: nothing is opened in Maya and nothing runs.

A ``.ma`` file is a list of MEL commands (Autodesk, "Organization of Maya ASCII files": file
references, requires, currentUnit, createNode with setAttr, script nodes). The faces of a mesh
are written as ``"f" <number of edges>`` (setAttr command, type polyFaces). A ``.mb`` file is
binary; Maya documents no way to look into one without opening it.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from devflow.errors import DevFlowError

MAX_STATEMENT = 4000  # characters kept of one command; the numbers of a mesh are only counted
_NODE = re.compile(r"createNode (\w+)")
_NAME = re.compile(r' -n "([^"]*)"')
_PARENT = re.compile(r' -p "([^"]*)"')
_VALUE = re.compile(r'setAttr(?: -\w+(?: \d+)?)* "\.(\w+)"(?: -type "\w+")? (.*?)\s*;?$', re.S)
_FACE = re.compile(r"(?<![\w.])f (\d+)")
_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')
_PLACED = {"t": "translate", "r": "rotate", "s": "scale"}


def _statements(path: Path) -> Iterator[tuple[str, int, int]]:
    """Every command, cut to its beginning, with the faces and triangles written in it."""
    kept: list[str] = []
    size = faces = triangles = 0
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not kept and (not line.strip() or line.startswith("//")):
                continue
            if size < MAX_STATEMENT:
                kept.append(line[:MAX_STATEMENT])
                size += len(line)
            if "polyFaces" in kept[0]:
                for sides in _FACE.findall(line):
                    faces, triangles = faces + 1, triangles + int(sides) - 2
            if line.rstrip().endswith(";"):
                yield "".join(kept).strip(), faces, triangles
                kept, size, faces, triangles = [], 0, 0, 0


def read(path: Path, *, limit: int = 100) -> dict[str, Any]:
    if path.suffix.lower() != ".ma":
        raise DevFlowError(
            f"{path.name}: only a Maya ASCII file (.ma) can be read without opening it"
        )
    with path.open("rb") as fh:
        if fh.read(6) != b"//Maya":
            raise DevFlowError(f"{path.name} is not a Maya ASCII file")
    kinds: Counter[str] = Counter()
    nodes: dict[str, dict[str, Any]] = {}  # transforms and joints by their full path
    out: dict[str, Any] = {"plugins": [], "references": [], "pictures": [], "scripts": []}
    kind, name, place = "", "", ""
    for said, faces, triangles in _statements(path):
        if found := _NODE.match(said):
            kind, named, parent = found[1], _NAME.search(said), _PARENT.search(said)
            name = named[1] if named else ""
            above = _full(nodes, parent[1]) if parent else ""
            kinds[kind] += 1
            place = above
            if kind in ("transform", "joint"):
                place = f"{above}|{name}"
                nodes[place] = {"name": place, "type": kind}
            elif above in nodes:
                nodes[above].setdefault("shapes", []).append(kind)
            if kind == "script":
                out["scripts"].append(name)
        elif faces and place in nodes:
            mesh = nodes[place].setdefault("mesh", {"faces": 0, "triangles": 0})
            mesh["faces"] += faces
            mesh["triangles"] += triangles
        elif value := _VALUE.match(said):
            if value[1] == "ftn":
                out["pictures"].append(value[2].strip('"'))
            elif value[1] in _PLACED and kind in ("transform", "joint"):
                nodes[place][_PLACED[value[1]]] = [round(float(n), 4) for n in value[2].split()]
            elif value[1] == "b" and (time := re.search(r"-min (\S+) -max (\S+)", value[2])):
                out["playback"] = [float(time[1]), float(time[2])]
        elif said.startswith("requires"):
            words = _QUOTED.findall(said)
            if said.startswith("requires maya"):
                out["maya"] = words[0] if words else None
            elif len(words) > 1:
                out["plugins"].append(words[-2])
        elif said.startswith("currentUnit"):
            out["units"] = said.removeprefix("currentUnit").strip(" ;")
        elif said.startswith("file -r") and (words := _QUOTED.findall(said)):
            if words[-1] not in out["references"]:
                out["references"].append(words[-1])
        elif not said.startswith("setAttr"):
            kind = place = ""  # select, connectAttr: the values that follow are another node's
    objects = [n for p, n in nodes.items() if p.count("|") > 1 or n.get("shapes") != ["camera"]]
    return {
        "file": path.name,
        **{k: v for k, v in out.items() if v},
        "nodes": dict(kinds.most_common(30)),
        "found": len(objects),
        "objects": objects[:limit],
    }


def _full(nodes: dict[str, dict[str, Any]], name: str) -> str:
    """The path of a parent, which the file writes only as far as it must to name one node."""
    if name in nodes:
        return name
    end = "|" + name.lstrip("|")
    return next((p for p in reversed(nodes) if p.endswith(end)), end)
