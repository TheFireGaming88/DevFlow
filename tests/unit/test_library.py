"""The library of reusable pieces, and the MCP server that gives it to the working model."""

from __future__ import annotations

import base64
import json
import threading
from pathlib import Path
from typing import Any

import pytest

from devflow.domain.enums import KnowledgeStatus
from devflow.domain.models import Task
from devflow.errors import DevFlowError, NotFoundError, ValidationError
from devflow.experience.service import ExperienceService
from devflow.mcp.library_server import MAX_TEXT, TOOLS, LibraryTools
from devflow.orchestrator.task_service import TaskService
from devflow.repertoire import library as library_mod
from devflow.repertoire.library import Item, Library
from devflow.storage.db import Database
from devflow.storage.repositories import projects as projects_repo


@pytest.fixture
def game(tmp_path: Path) -> Path:
    root = tmp_path / "game"
    for name, text in (
        ("src/timer/Timer.luau", "return {}"),
        ("src/timer/ui/Clock.luau", "return 1"),
        ("other.txt", "x"),
    ):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


@pytest.fixture(autouse=True)
def nothing_shipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(library_mod, "shipped", lambda: ())


def item(item_id: str = "round-timer", **changes: Any) -> Item:
    given: dict[str, Any] = {
        "id": item_id,
        "kind": "code",
        "title": "Round timer",
        "about": "Counts a round down for everybody.",
        "tags": ["round", "countdown"],
        "use": "Timer.start(60)",
        "files": ["src/timer"],
    }
    return Item.model_validate({**given, **changes})


def test_what_ships_can_be_read() -> None:
    for folder in library_mod.SHIPPED.glob("*/item.json"):
        entry = Item.model_validate_json(folder.read_text(encoding="utf-8"))
        assert entry.id == folder.parent.name
        assert entry.files and all((folder.parent / f).is_file() for f in entry.files), entry.id


def test_saving_again_keeps_every_version(db: Database, game: Path) -> None:
    library = Library(db)
    first = library.save(item(), game)
    assert first.versions == [1] and first.item.files == ["Timer.luau", "ui/Clock.luau"]
    (game / "src/timer/Timer.luau").write_text("return 2", encoding="utf-8")
    second = library.save(item(use="Timer.start(90)"), game)
    assert second.versions == [2, 1] and second.item.use == "Timer.start(90)"
    assert (second.folder / "Timer.luau").read_text() == "return 2"
    assert (second.folder.parent / "1" / "Timer.luau").read_text() == "return {}"

    # A newest version that broke does not hide the one before.
    (second.folder / "item.json").write_text("{", encoding="utf-8")
    assert library.get("round-timer").folder.name == "1"

    library.remove("round-timer")
    with pytest.raises(NotFoundError):
        library.get("round-timer")
    (trashed,) = (db.path.parent / "repertoire" / "trash").iterdir()
    assert (trashed / "versions" / "1" / "Timer.luau").is_file()


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"files": ["../secret.txt"]}, "outside the project"),
        ({"files": [".env"]}, "outside the project"),
        ({"files": ["."]}, "not the whole project"),
        ({"files": ["nothing.txt"]}, "there is no file"),
        ({"files": []}, "name the files"),
        ({"files": ["aux.txt"]}, "does not work everywhere"),
        ({"files": ["sub/item.json"]}, "does not work everywhere"),
        ({"files": ["key.txt"]}, "password or key"),
        ({"files": ["big.bin"]}, "larger than 5 MB"),
        ({"files": ["many"]}, "at most 40 files"),
        ({"use": "Use sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA"}, "password or key"),
        ({"id": "nul"}, "letters, digits"),
    ],
)
def test_what_the_library_refuses(
    db: Database, game: Path, changes: dict[str, Any], problem: str
) -> None:
    (game.parent / "secret.txt").write_text("x")
    (game / ".env").write_text("A=1")
    (game / "aux.txt").write_text("x")
    (game / "sub").mkdir()
    (game / "sub" / "item.json").write_text("{}")
    (game / "key.txt").write_text("token = 'sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA'")
    (game / "big.bin").write_bytes(b"\xff" * (5 * 1024 * 1024 + 1))
    (game / "many").mkdir()
    for n in range(41):
        (game / "many" / f"{n}.txt").write_text("x")
    with pytest.raises(ValidationError, match=problem):
        Library(db).save(item(**changes), game)
    assert not list((db.path.parent / "repertoire").rglob("item.json"))


def test_a_different_file_in_the_project_stays(db: Database, game: Path) -> None:
    library = Library(db)
    library.save(item(), game)
    (game / "lib/ui").mkdir(parents=True)
    (game / "lib/ui/Clock.luau").write_text("mine", encoding="utf-8")
    done = library.add_to_project("round-timer", game, "lib")
    assert done == {"written": ["lib/Timer.luau"], "same": [], "different": ["lib/ui/Clock.luau"]}
    assert (game / "lib/ui/Clock.luau").read_text() == "mine"
    assert library.add_to_project("round-timer", game, "lib")["same"] == ["lib/Timer.luau"]
    for folder in ("..", "/etc", ".git/hooks"):
        with pytest.raises(ValidationError, match="outside the project"):
            library.add_to_project("round-timer", game, folder)


def test_the_best_match_then_the_best_liked_comes_first(db: Database, game: Path) -> None:
    library, tasks = Library(db), TaskService(db)
    library.save(item(), game)
    library.save(item("wave-spawner", title="Wave spawner", about="Rounds of enemies."), game)
    library.save(item("smoke", kind="vfx", title="Smoke", tags=["puff"], about="Round puffs"), game)
    assert library.search("round timers")[0].item.id == "round-timer"
    assert [e.item.id for e in library.search("puffs")] == ["smoke"]
    assert [e.item.id for e in library.search("round", "vfx")] == ["smoke"]
    assert library.search("teapot") == []

    good, bad = tasks.submit("a").id, tasks.submit("b").id
    for task_id in (good, bad, bad):  # twice in one task is one use
        library.note_use("wave-spawner", task_id)
    library.note_use("smoke", good)
    ExperienceService(db).rate(good, 1)
    ExperienceService(db).rate(bad, -1)
    best = library.search("")
    assert [(e.item.id, e.uses, e.rating) for e in best] == [
        ("smoke", 1, 1),
        ("wave-spawner", 2, 0),
        ("round-timer", 0, 0),
    ]
    ExperienceService(db).rate(bad, 0)  # the opinion is taken back
    assert library.get("wave-spawner").rating == 1


# --- the MCP server ----------------------------------------------------------------------


@pytest.fixture
def tools(db: Database, game: Path) -> LibraryTools:
    with db.transaction() as conn:
        projects_repo.create(conn, name="Obby", root_path=str(game))
    task: Task = TaskService(db).submit("make a timer", project="Obby")
    told: list[tuple[str, dict[str, Any]]] = []
    server = LibraryTools(db, root=game, task=task, tell=lambda k, p: told.append((k, p)))
    server.told = told  # type: ignore[attr-defined]
    return server


def call(tools: LibraryTools, name: str, **args: Any) -> str:
    done = tools.call(name, args, threading.Event(), lambda _: None)
    said = "\n".join(c["text"] for c in done["content"] if c["type"] == "text")
    assert not done["isError"], said
    return said


GIVEN = {
    "id": "Round Timer",
    "kind": "code",
    "title": "Round timer",
    "about": "Counts a round down.",
    "use": "Timer.start(60)",
    "tags": ["round"],
    "files": ["src/timer"],
    "styles": ["unknown"],
}


def test_a_piece_goes_from_one_project_to_the_next(tools: LibraryTools, game: Path) -> None:
    assert call(tools, "library_search", query="timer") == "nothing like it in the library"
    said = call(tools, "library_save", **GIVEN)
    assert said == "saved round-timer, version 1: Timer.luau, ui/Clock.luau"
    entry = tools.library.get("round-timer")
    assert entry.item.origin["project"] == "Obby" and entry.item.styles == [] and entry.uses == 1
    assert tools.told == [  # type: ignore[attr-defined]
        ("library.saved", {"id": "round-timer", "title": "Round timer", "version": 1})
    ]
    assert "- round-timer (code): Round timer. Counts a round down. Used 1 times" in call(
        tools, "library_search", query="round", kind="code"
    )
    said = call(tools, "library_get", id="round-timer")
    assert "Timer.start(60)" in said and "## ui/Clock.luau\n\nreturn 1" in said
    said = call(tools, "library_add_to_project", id="round-timer", folder="kit")
    assert said == "copied: kit/Timer.luau, kit/ui/Clock.luau"
    (game / "kit/Timer.luau").write_text("changed", encoding="utf-8")
    said = call(tools, "library_add_to_project", id="round-timer", folder="kit")
    assert "NOT copied, a different file is there: kit/Timer.luau" in said


def test_long_and_binary_files_are_only_named(tools: LibraryTools, game: Path) -> None:
    (game / "long.txt").write_text("y" * (MAX_TEXT + 1), encoding="utf-8")
    (game / "picture.png").write_bytes(b"\x89PNG\xff")
    call(tools, "library_save", **{**GIVEN, "files": ["long.txt", "picture.png", "other.txt"]})
    said = call(tools, "library_get", id="round-timer")
    assert "## long.txt\n\n(too long to show" in said and "## picture.png\n\n(not a text" in said
    assert "## other.txt\n\nx" in said


def test_a_style_is_remembered_with_its_picture(tools: LibraryTools, game: Path) -> None:
    (game / "look.png").write_bytes(b"\x89PNG")
    said = call(
        tools,
        "library_save_style",
        id="Il mio stile",
        kind="model",
        title="Carta piegata",
        about="Pieghe nette e colori pastello.",
        keywords=["carta piegata"],
        recipe="Fold every edge.",
        picture="look.png",
    )
    assert "il-mio-stile" in said
    done = tools.call("library_style", {"id": "il-mio-stile"}, threading.Event(), lambda _: None)
    words, picture = done["content"]
    assert "Fold every edge." in words["text"]
    assert base64.b64decode(picture["data"]) == b"\x89PNG" and picture["mimeType"] == "image/png"
    for wrong, problem in (
        ({"picture": "../x.png"}, "no picture"),
        ({"kind": "poem"}, "kind"),
        ({"recipe": " "}, "say `recipe`"),
    ):
        given = {"id": "a", "kind": "vfx", "title": "t", "about": "a", "recipe": "r"}
        with pytest.raises(DevFlowError, match=problem):
            call(tools, "library_save_style", **{**given, **wrong})


def test_a_lesson_noted_during_the_work(tools: LibraryTools, db: Database) -> None:
    rule = "Anchor every part of a map before it is saved"
    assert call(tools, "library_lesson", statement=rule, evidence="it fell", area="ui") == "noted"
    (record,) = ExperienceService(db).list_records()
    assert record.status == KnowledgeStatus.CANDIDATE
    assert record.provenance["areas"] == ["ui"] and record.evidence == ["it fell"]
    assert call(tools, "library_lesson", statement=rule, evidence="again") == "known already"
    with pytest.raises(DevFlowError, match="too short"):
        call(tools, "library_lesson", statement="tiny", evidence="x")


def test_the_tools_cost_little(tools: LibraryTools) -> None:
    # Every run that builds reads them: about four characters are a token.
    assert len(json.dumps(TOOLS)) < 4_800
    assert tools.call("nothing", {}, threading.Event(), lambda _: None)["isError"]
