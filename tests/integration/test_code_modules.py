"""The code modules of the library: their form, and what they do where Lune is installed."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from devflow.repertoire.library import SHIPPED, Item

MODULES = (
    "cleaner",
    "loader",
    "net",
    "player-store",
    "pool",
    "scheduler",
    "signal",
    "spring",
    "state-machine",
    "weighted",
)
LUNE = shutil.which("lune")
LUAU = Path(__file__).parents[1] / "luau" / "code"


@pytest.mark.parametrize("module", MODULES)
def test_a_module_is_one_documented_strict_file(module: str) -> None:
    folder = SHIPPED / module
    item = Item.model_validate_json((folder / "item.json").read_text(encoding="utf-8"))
    assert (item.id, item.kind, len(item.files)) == (module, "code", 1)
    name = Path(item.files[0]).stem
    source = (folder / item.files[0]).read_text(encoding="utf-8")
    assert source.startswith(f"--!strict\n--[[\n\t{name}: ")
    assert source.endswith(f"\nreturn {name}\n")
    assert source.isascii()
    # What the engine replaced: task.wait and its family.
    assert not re.search(r"(?<![\w.:])(wait|spawn|delay)\(", source.split("]]", 1)[1])
    # The short text names only what the module has.
    for used in re.findall(r"[:.]([A-Z]\w+|new)\(", item.use):
        assert re.search(rf"\b{used}\b", source), used
    assert not re.search(r"\brequire\(", source.split("]]", 1)[1])  # each stands alone


@pytest.mark.skipif(LUNE is None, reason="needs Lune (github.com/lune-org/lune)")
def test_the_modules_do_what_they_say() -> None:
    assert LUNE is not None
    done = subprocess.run(
        [LUNE, "run", str(LUAU / "modules.luau"), str(SHIPPED)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=100,
        check=False,
    )
    # The count too: Lune also ends with 0 when a script stops in the middle of a wait.
    assert re.search(r"^\d+ tests, 0 failed$", done.stdout, re.M), done.stdout + done.stderr
