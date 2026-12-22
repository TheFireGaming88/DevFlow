"""Opening the port when Maya starts: only DevFlow's own block is added and removed."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from devflow.errors import NotFoundError, ValidationError
from devflow.mcp.maya_startup import maya_folder, set_startup, versions


@pytest.fixture
def maya(tmp_path: Path) -> Path:
    for name in ("2027", "2025", "projects"):
        (tmp_path / "maya" / name).mkdir(parents=True)
    return tmp_path / "maya"


def test_versions_that_ran_here(maya: Path) -> None:
    assert [(v.version, v.enabled) for v in versions(maya)] == [("2027", False), ("2025", False)]
    assert versions(maya / "nowhere") == []
    with pytest.raises(NotFoundError):
        set_startup("2026", True, folder=maya)


def test_on_and_off_leaves_nothing(maya: Path) -> None:
    on = set_startup("2027", True, folder=maya)
    assert [v.enabled for v in on] == [True, False]
    file = on[0].file
    first = file.read_bytes()
    set_startup("2027", True, folder=maya)
    assert file.read_bytes() == first  # not added twice
    set_startup("2027", False, folder=maya)
    assert not file.exists()


@pytest.mark.parametrize(
    "own", ["import mytools\r\nmytools.go()\r\n", "import mytools", "\nx = 1\n"]
)
def test_the_users_own_lines_stay_byte_for_byte(maya: Path, own: str) -> None:
    file = maya / "2027" / "scripts" / "userSetup.py"
    file.parent.mkdir()
    file.write_bytes(own.encode())
    set_startup("2027", True, folder=maya)
    assert file.read_bytes().startswith(own.encode())
    set_startup("2027", False, folder=maya)
    assert file.read_text().strip() == own.replace("\r\n", "\n").strip()


def test_a_file_in_another_encoding_is_left_alone(maya: Path) -> None:
    file = maya / "2027" / "scripts" / "userSetup.py"
    file.parent.mkdir()
    file.write_bytes(b"# caff\xe8\n")
    with pytest.raises(ValidationError, match="not UTF-8"):
        set_startup("2027", True, folder=maya)
    assert file.read_bytes() == b"# caff\xe8\n"


@pytest.mark.parametrize("batch", [False, True])
def test_what_the_block_does_in_maya(
    maya: Path, monkeypatch: pytest.MonkeyPatch, batch: bool
) -> None:
    file = set_startup("2027", True, folder=maya, port=7123)[0].file
    opened: list[dict[str, str]] = []
    later: list[object] = []
    cmds = types.ModuleType("maya.cmds")
    cmds.about = lambda **_: batch  # type: ignore[attr-defined]
    cmds.commandPort = lambda **kw: opened.append(kw)  # type: ignore[attr-defined]
    utils = types.ModuleType("maya.utils")
    utils.executeDeferred = later.append  # type: ignore[attr-defined]
    package = types.ModuleType("maya")
    package.cmds, package.utils = cmds, utils  # type: ignore[attr-defined]
    for name, module in (("maya", package), ("maya.cmds", cmds), ("maya.utils", utils)):
        monkeypatch.setitem(sys.modules, name, module)
    exec(compile(file.read_text(), str(file), "exec"), {})
    assert opened == [] and len(later) == 1
    later[0]()  # type: ignore[operator]
    assert opened == ([] if batch else [{"name": "127.0.0.1:7123", "sourceType": "python"}])


def test_the_folder_follows_mayas_own_setting(tmp_path: Path) -> None:
    assert maya_folder({"MAYA_APP_DIR": str(tmp_path)}) == tmp_path
    assert maya_folder({}, "darwin").parts[-3:] == ("Preferences", "Autodesk", "maya")
