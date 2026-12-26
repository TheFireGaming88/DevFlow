"""The recordings that ship: the index is true, and they play in a page and in a game."""

from __future__ import annotations

import json
import re
import subprocess
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from devflow.mcp import sounds
from devflow.repertoire.styles import built_in
from devflow.skills.service import GUIDES

from .test_media import FFMPEG, call, needs_browser, needs_ffmpeg, project, server
from .test_motion_kit import LIBRARY, LUAU, RUNTIME, needs_luau, node

__all__ = ["project"]
RATE = 8000
FREE = ("CC0", "Public Domain")


def every_file() -> list[tuple[str, dict[str, Any], int]]:
    return [(name, one, n) for name, one in sounds.kit().items() for n in range(len(one["files"]))]


def heard(path: Path) -> tuple[float, array[float]]:
    """The peak in dB of a file, and its samples at a low rate."""
    done = subprocess.run(
        [str(FFMPEG), "-hide_banner", "-nostats", "-i", str(path), "-af",
         "astats=measure_perchannel=none:measure_overall=Peak_level",
         "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        capture_output=True, timeout=60, check=True,
    )  # fmt: skip
    peak = re.search(rb"Peak level dB: (\S+)", done.stderr)
    assert peak, done.stderr
    return float(peak[1]), array("f", done.stdout)


def test_every_recording_has_its_file_and_a_free_source() -> None:
    kit = sounds.kit()
    assert len(kit) > 120
    for item, index in sounds.KITS.items():
        folder = LIBRARY / item
        listed = {f for one in kit.values() if one["item"] == item for f in one["files"]}
        assert {p.relative_to(folder).as_posix() for p in folder.rglob("*.ogg")} == listed, index
        sources = json.loads((folder / "sources.json").read_text("utf-8"))
        assert set(sources["files"]) == listed
        for source in sources["sources"]:
            assert source["licence"].startswith(FREE), source
            assert source["page"].startswith("https://") and source["author"], source
        for file, parts in sources["files"].items():
            assert parts and all(n < len(sources["sources"]) for n, _ in parts), file
        said = (folder / "CREDITS.md").read_text("utf-8")
        assert all(s["page"] in said for s in sources["sources"])
    for name, one in kit.items():
        assert len(one["files"]) == len(one["seconds"]) == len(one["hit"]) or one["hit"] == [0]
        assert one["about"] and one["words"], name


@needs_ffmpeg
def test_the_recordings_are_what_the_index_says() -> None:
    files = every_file()
    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(lambda f: heard(LIBRARY / f[1]["item"] / f[1]["files"][f[2]]), files))
    wrong = []
    for (name, one, n), (peak, wave) in zip(files, got, strict=True):
        loud = max(map(abs, wave))
        starts = next(i for i, s in enumerate(wave) if abs(s) > loud / 300) / RATE
        faults = {
            "clips": peak > -0.5,
            "is faint": peak < -36,
            "length": abs(len(wave) / RATE - one["seconds"][n]) > 0.03,
            "starts late": starts > 0.12,
        }
        wrong += [f"{name} {n + 1}: {what}" for what, bad in faults.items() if bad]
    assert not wrong


def test_a_step_is_softer_than_an_explosion() -> None:
    loud = {name: one["loud"] for name, one in sounds.kit().items()}
    order = [
        "ui-hover",
        "step-wood",
        "blade-swing",
        "impact-metal",
        "impact-heavy",
        "explosion-big",
    ]
    assert [loud[n] for n in order] == sorted(loud[n] for n in order)
    assert max(loud.values()) < -8 and min(loud.values()) > -30


@needs_browser
@needs_ffmpeg
def test_a_page_plays_the_kit_on_the_second(project: Path) -> None:
    (project / "hit.html").write_text(
        """<!doctype html><meta charset=utf-8><script>
        window.soundtrack = (ctx) => df.sound.cues(ctx, [
          [1.5, "thunder-near", { before: 0.03 }], [1.5, "boom"],
          [1.3, "riser", { until: 1.2, db: -12 }]]);</script>""",
        encoding="utf-8",
    )
    said, _ = call(server(project), "media_render", page="hit.html", out="hit.wav", seconds=3)
    assert "the page reported" not in said, said
    _, wave = heard(project / "hit.wav")

    def level(start: float, end: float) -> float:
        part = wave[int(start * RATE) : int(end * RATE)]
        return float((sum(s * s for s in part) / len(part)) ** 0.5)

    steps = [level(n / 20, n / 20 + 0.05) for n in range(60)]
    assert 1.45 <= steps.index(max(steps)) / 20 <= 1.7
    assert level(1.5, 1.6) > 8 * level(1.22, 1.45)  # the hole in front of the blow


@needs_luau
def test_the_module_for_roblox_plays_as_promised() -> None:
    kit = LIBRARY / "sound-kit/SoundKit.luau"
    seen = node(LUAU / "run.mjs", RUNTIME, kit, LUAU / "sounds.luau")
    assert seen["twice"] == 0 and seen["pitches"] > 50  # never the same twice in a row
    assert 0.85 < seen["softest"] < seen["loudest"] < 1.15
    assert (seen["voices"], seen["left"]) == (6, 0)  # not more at once, nothing stays behind
    assert (seen["mode"], seen["far"], seen["holder"]) == ("InverseTapered", 180, "Terrain")
    assert (seen["bus"], seen["click"], seen["interface"]) == ("Effects", "SoundService", 0.25)
    # The new tune waits for the bar, both keep one level together, and the old one is gone.
    assert (seen["battle"], seen["waited"], seen["cosy"]) == (1, 1, 1) and seen["gone"]
    assert abs(seen["power"] - 1) < 0.01
    assert seen["ducked"] == pytest.approx(0.251, abs=0.01) == seen["again"] and seen["back"] == 1
    assert seen["muffled"] < -20 and seen["silent"] and seen["bed"]
    assert (seen["steps"], seen["air"], seen["stopped"]) == (4, 0, 0) and seen["wood"]
    assert seen["stone"] == "rbxassetid://42" and seen["idle"]


def test_styles_and_guide_name_only_sounds_that_are_there() -> None:
    kit = sounds.kit()
    first = {name.partition("-")[0] for name in kit}
    styles = [s for s in built_in() if s.kind == "sound"]
    assert 8 <= len(styles) <= 12
    texts = {s.id: s.recipe for s in styles}
    assert all(s.sound for s in styles)
    guide = GUIDES / "devflow-sound-design" / "SKILL.md"
    texts["guide"] = guide.read_text(encoding="utf-8").replace("sound-design", "")
    for where, text in texts.items():
        named = set(re.findall(r"\b[a-z]+(?:-[a-z]+)+\b", text))
        unknown = {n for n in named if n.partition("-")[0] in first and n not in kit}
        assert not unknown, where
        assert len(named & set(kit)) >= 5, where
