"""The user's own icons: found, searched, seen as one sheet, taken into the project."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devflow import desktop_help
from devflow.errors import DevFlowError
from devflow.mcp.media_server import MediaTools
from devflow.media import icons
from tests.integration.test_media import needs_browser
from tests.integration.test_studio_import import png


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "Documents" / "UI - RobloxIcons"
    red = png(32, 32, [[220, 30, 30, 255] * 32] * 32)
    for name in ("GoldCoin.png", "currency/gem_blue.png", "Bomb2.png", "readme.txt"):
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(red)
    (folder / "arrow.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<path fill="#00ff00" d="M0 5 5 0 10 5z"/></svg>',
        encoding="utf-8",
    )
    (tmp_path / "Documents" / "silicone").mkdir()
    (tmp_path / "Documents" / "Icons empty").mkdir()
    return folder


@pytest.fixture
def ask(folder: Path, tmp_path: Path) -> Callable[..., dict[str, Any]]:
    root = tmp_path / "game"
    root.mkdir()
    media = MediaTools(None, home=tmp_path, root=root, icon_folders=lambda: [folder])  # type: ignore[arg-type]
    return lambda **args: media.call("media_icons", args, threading.Event(), lambda _: None)


def said(answer: dict[str, Any]) -> str:
    return "\n".join(c["text"] for c in answer["content"] if c["type"] == "text")


def test_the_folder_is_found_by_its_name_or_chosen(folder: Path, tmp_path: Path) -> None:
    documents = tmp_path / "Documents"
    assert icons.collections("", [documents, tmp_path / "nowhere"]) == [folder]
    assert icons.collections(str(folder / "currency"), [documents]) == [folder / "currency"]
    assert icons.collections(str(tmp_path / "gone"), [documents]) == []


def test_the_choice_is_kept(home: Path, folder: Path) -> None:
    home.mkdir(exist_ok=True)
    desktop_help.save_preferences(home, {"icons": str(folder)})
    assert desktop_help.icon_folders(home) == [folder]
    assert desktop_help.load_preferences(home).theme == "system"


def test_words_that_fit_nothing_say_what_is_there(ask: Callable[..., dict[str, Any]]) -> None:
    words = said(ask(words="dragon"))
    assert "None of the 4 names" in words and "currency" in words


def test_only_what_is_in_the_collection_is_taken(ask: Callable[..., dict[str, Any]]) -> None:
    with pytest.raises(DevFlowError, match="not in the collection"):
        ask(take=["../../secret.png"])
    with pytest.raises(DevFlowError, match="outside the project"):
        ask(take=["GoldCoin.png"], folder="../elsewhere")


def test_without_a_collection_it_says_to_draw(tmp_path: Path) -> None:
    media = MediaTools(None, home=tmp_path, root=tmp_path)  # type: ignore[arg-type]
    answer = media.call("media_icons", {"words": "coin"}, threading.Event(), lambda _: None)
    assert "Draw your own" in said(answer) and not answer["isError"]


@needs_browser
def test_a_sheet_shows_them_and_the_chosen_become_png(
    ask: Callable[..., dict[str, Any]], tmp_path: Path
) -> None:
    answer = ask(words="gold money gem")
    assert answer["content"][0]["type"] == "image"
    assert "GoldCoin.png (32x32)" in said(answer) and "currency/gem_blue.png" in said(answer)
    assert "Bomb2" not in said(answer)
    assert len(said(ask()).splitlines()) == 4
    assert said(ask(take=["Bomb2.png", "arrow.svg"])).split() == [
        "assets/icons/Bomb2.png",
        "assets/icons/arrow.png",
    ]
    assert icons.pixels(tmp_path / "game" / "assets" / "icons" / "arrow.png") == "512x512"
