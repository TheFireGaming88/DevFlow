"""Opening the port when Maya starts: only DevFlow's own block is added and removed."""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest

from devflow.errors import NotFoundError, ValidationError
from devflow.mcp.maya_port import maya_folder
from devflow.mcp.maya_startup import set_startup, versions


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
    file = set_startup("2027", True, folder=maya)[0].file
    opened: list[dict[str, str]] = []
    taken = {"127.0.0.1:7002"}  # by another program
    later: list[object] = []
    cmds = types.ModuleType("maya.cmds")
    cmds.about = lambda **_: batch  # type: ignore[attr-defined]

    def port(asked: str | None = None, **kw: str) -> bool:
        if asked is None:
            if kw["name"] in taken:
                raise RuntimeError("Socket Error: No command port created. (10048)")
            opened.append(kw)
        return any(o["name"] == asked for o in opened) or asked == "127.0.0.1:7003"  # a MEL port

    cmds.commandPort = port  # type: ignore[attr-defined]
    ticks: list[object] = []

    class Timer:
        def __init__(self, parent: object) -> None:
            self.timeout = types.SimpleNamespace(connect=ticks.append)

        def start(self, every: int) -> None:
            assert every == 5000

    qt = types.ModuleType("PySide6")
    core = types.SimpleNamespace(instance=lambda: None)
    qt.QtCore = types.SimpleNamespace(  # type: ignore[attr-defined]
        QTimer=Timer, QCoreApplication=core
    )
    monkeypatch.setitem(sys.modules, "PySide6", qt)
    utils = types.ModuleType("maya.utils")
    utils.executeDeferred = later.append  # type: ignore[attr-defined]
    package = types.ModuleType("maya")
    package.cmds, package.utils = cmds, utils  # type: ignore[attr-defined]
    for name, module in (("maya", package), ("maya.cmds", cmds), ("maya.utils", utils)):
        monkeypatch.setitem(sys.modules, name, module)
    exec(compile(file.read_text(), str(file), "exec"), {})
    assert opened == [] and len(later) == 1
    later[0]()  # type: ignore[operator]
    assert opened == ([] if batch else [{"name": "127.0.0.1:7004", "sourceType": "python"}])
    assert len(ticks) == (0 if batch else 1)
    said = maya / "devflow-ports" / str(os.getpid())
    assert said.exists() is not batch and (batch or said.read_text() == "7004")
    for tick in ticks:
        tick()  # type: ignore[operator]
        assert len(opened) == 1  # it is open: left alone
        opened.clear()
        tick()  # type: ignore[operator]
        assert len(opened) == 1  # it was closed: open again


def test_the_folder_follows_mayas_own_setting(tmp_path: Path) -> None:
    assert maya_folder({"MAYA_APP_DIR": str(tmp_path)}) == tmp_path
    assert maya_folder({}, "darwin").parts[-3:] == ("Preferences", "Autodesk", "maya")


def test_an_edited_block_never_costs_the_users_lines(maya: Path) -> None:
    set_startup("2027", True, folder=maya)
    file = maya / "2027" / "scripts" / "userSetup.py"
    lines = file.read_text(encoding="utf-8").splitlines()
    broken = [ln for ln in lines if not ln.startswith("# <<< DevFlow")] + ["import mine"]
    file.write_text("\n".join(broken) + "\n", encoding="utf-8")
    before = file.read_bytes()
    for wanted in (False, True):
        with pytest.raises(ValidationError, match="edited"):
            set_startup("2027", wanted, folder=maya)
        assert file.read_bytes() == before


def test_the_first_change_keeps_a_copy(maya: Path) -> None:
    file = maya / "2027" / "scripts" / "userSetup.py"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("import mine\n", encoding="utf-8")
    set_startup("2027", True, folder=maya)
    assert file.with_name("userSetup.py.before-devflow").read_text("utf-8") == "import mine\n"


def test_one_unreadable_file_does_not_hide_the_other_versions(maya: Path) -> None:
    (maya / "2030" / "scripts").mkdir(parents=True)
    (maya / "2030" / "prefs").mkdir()
    (maya / "2030" / "scripts" / "userSetup.py").write_bytes("# à".encode("latin-1"))
    assert {"2027", "2030"} <= {v.version for v in versions(maya)}
