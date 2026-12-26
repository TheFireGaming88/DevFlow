"""Finding sounds: by words in two languages, and from outside only what is free, after a yes."""

from __future__ import annotations

import hashlib
import json
import threading
import urllib.parse
from pathlib import Path
from typing import Any

import pytest

from devflow.errors import DevFlowError
from devflow.mcp import sounds
from devflow.mcp.media_server import MediaTools
from devflow.mcp.sounds import Sounds

OGG, WAV = b"OggS" + b"\0" * 40, b"RIFF" + b"\1" * 40


@pytest.mark.parametrize(
    ("words", "name"),
    [
        ("spada", "blade-draw"),
        ("sword clash", "blade-clash"),
        ("passi sulla neve", "step-snow"),
        ("footsteps on wood", "step-wood"),
        ("ruggito di drago", "roar-dragon"),
        ("tuono vicino", "thunder-near"),
        ("moneta", "ui-coin"),
        ("level up", "ui-levelup"),
        ("oggetto raro", "ui-rare"),
        ("evocazione", "magic-summon"),
        ("bosco", "bed-forest"),
        ("musica triste", "music-sad"),
        ("anime battle music", "music-battle"),
        ("colpo pesante sul terreno", "impact-ground"),
    ],
)
def test_words_find_the_right_sound(words: str, name: str) -> None:
    assert name in sounds.search(words, count=2)


def test_a_search_can_ask_for_short_ones_and_may_find_nothing() -> None:
    kit = sounds.kit()
    assert all(min(kit[n]["seconds"]) <= 0.5 for n in sounds.search("ui", longest=0.5))
    assert sounds.search("") == [] == sounds.search("zzqq")


class Outside:
    """Wikimedia Commons and the Internet Archive in the form they answered on 2026-12-26."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.pages = [
            self._page(
                1, "Violin by.ogg", "cc-by-4.0", "CC BY 4.0", "<a href='x'>Ann &amp; Bo</a>"
            ),
            self._page(2, "Violin sa.ogg", "cc-by-sa-4.0", "CC BY-SA 4.0", "Cleo"),
            self._page(3, "Violin nc.ogg", "cc-by-nc-4.0", "CC BY-NC 4.0", "Dan"),
            self._page(4, "Violin?.ogg", "", "", "Eve"),
            self._page(5, "Violin free.ogg", "cc0", "CC0", "Finn"),
            self._page(6, "Violin.mid", "cc0", "CC0", "Gus"),
            self._page(7, "Violin nameless.ogg", "cc-by-3.0", "CC BY 3.0", ""),
            self._page(9, "Violin odd.ogg", "cc-by-2.0-nc", "CC BY-NC 2.0", "Ida"),
            self._page(8, "Violin old.ogg", "pd-old", "Public domain", "Hal"),
        ]

    @staticmethod
    def _page(n: int, title: str, code: str, licence: str, artist: str) -> dict[str, Any]:
        said = {"License": code, "LicenseShortName": licence, "Artist": artist,
                "LicenseUrl": f"https://creativecommons.org/{code}"}  # fmt: skip
        return {
            "index": n,
            "title": f"File:{title}",
            "imageinfo": [
                {
                    "url": f"https://upload.wikimedia.org/{n}/{urllib.parse.quote(title)}?utm=x",
                    "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{n}",
                    "size": len(OGG),
                    "sha1": hashlib.sha1(OGG).hexdigest(),
                    "duration": 3.21,
                    "extmetadata": {k: {"value": v} for k, v in said.items() if v},
                }
            ],
        }

    def __call__(self, url: str, limit: int) -> bytes:
        self.asked.append(url)
        if "api.php" in url:
            return json.dumps(
                {"query": {"pages": {str(p["index"]): p for p in self.pages}}}
            ).encode()
        return OGG


class Asker:
    task_id = None

    def __init__(self, *answers: bool) -> None:
        self.answers = list(answers)
        self.asked: list[dict[str, Any]] = []

    def ask(self, category: Any, **given: Any) -> Any:
        self.asked.append({"category": category, **given})
        return type("Answer", (), {"allowed": self.answers.pop(0)})()


def use(media: MediaTools, **args: Any) -> tuple[bool, str]:
    done = media.call("media_sounds", args, threading.Event(), lambda _: None)
    return done["isError"], done["content"][0]["text"]


def media(tmp_path: Path, asker: Asker, fetch: Any, **given: Any) -> MediaTools:
    return MediaTools(
        asker,  # type: ignore[arg-type]
        home=tmp_path / "home", root=tmp_path, library=Sounds(fetch), **given,
    )  # fmt: skip


def test_the_kit_answers_without_asking_anybody(tmp_path: Path) -> None:
    outside, asker = Outside(), Asker()
    tools = media(tmp_path, asker, outside)
    failed, said = use(tools, words="musica epica")
    assert not failed and "music-epic" in said and "80 beats a minute" in said
    failed, said = use(tools, take=["ui-coin", "music-cute"], folder="assets/audio")
    assert not failed and "assets/audio/ui-coin-4.ogg" in said
    made = {p.name for p in (tmp_path / "assets/audio").iterdir()}
    assert len(made) == 6 and "CREDITS.md" in made
    assert "CC0" in (tmp_path / "assets/audio/CREDITS.md").read_text("utf-8")
    assert outside.asked == [] and asker.asked == []


def test_only_free_licences_are_found_and_only_after_a_yes(tmp_path: Path) -> None:
    outside, asker = Outside(), Asker(False, True, False, True)
    tools = media(tmp_path, asker, outside)
    _, said = use(tools, words="violin", more=True)
    assert "did not agree" in said and outside.asked == []
    _, said = use(tools, words="violin", more=True)
    assert len(outside.asked) == 1 and "violin" in asker.asked[1]["description"]
    found = [line.split(".ogg")[0] for line in said.splitlines() if line.startswith("commons:")]
    assert found == ["commons:Violin free", "commons:Violin old", "commons:Violin by"]
    assert "Ann & Bo, must be named" in said

    wanted = ["commons:Violin by.ogg", "commons:Violin free.ogg"]
    failed, said = use(tools, take=wanted)
    assert failed and "did not approve" in said and len(outside.asked) == 1
    assert "CC BY 4.0, Ann & Bo" in asker.asked[2]["description"]
    failed, said = use(tools, take=wanted)
    assert not failed and "ask for a credit" in said
    folder = tmp_path / sounds.FOLDER
    assert (folder / "Violin-by.ogg").read_bytes() == OGG
    credits = (folder / "CREDITS.md").read_text("utf-8")
    assert "Ann & Bo, CC BY 4.0" in credits and "Finn" in credits
    assert "Finn" not in said  # nothing is owed to CC0

    failed, said = use(media(tmp_path, Asker(), outside, ask=False), words="violin", more=True)
    assert not failed and "commons:Violin free" in said  # the user let the task work alone


def test_the_archive_is_searched_here_and_its_files_are_checked(tmp_path: Path) -> None:
    asked: list[str] = []

    def fetch(url: str, limit: int) -> bytes:
        asked.append(url)
        return WAV

    library = Sounds(fetch)
    one = library.archive("horse gallop", longest=30, count=1)[0]
    assert "orse" in one.about and one.licence == "CC0" and one.seconds <= 30 and asked == []
    with pytest.raises(DevFlowError, match="not the file"):
        library.take([one.id], tmp_path)
    assert asked == [one.url] and asked[0].startswith("https://archive.org/download/")
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(DevFlowError, match="no sound"):
        library.take(["commons:Never seen.ogg"], tmp_path)
    with pytest.raises(DevFlowError, match="refused"):
        sounds.fetch("https://example.org/a.ogg", 10)
    with pytest.raises(DevFlowError, match="refused"):
        sounds.fetch("http://archive.org/a.ogg", 10)


def test_sounds_stay_inside_the_project(tmp_path: Path) -> None:
    with pytest.raises(DevFlowError, match="outside"):
        use(media(tmp_path, Asker(), Outside()), take=["ui-click"], folder="../elsewhere")
