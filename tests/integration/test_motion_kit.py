"""The Luau modules for clips and effects, in a real Luau with a stand-in for Roblox.

They need `luau-web` from npm: DEVFLOW_LUAU_WEB is the path to its src/index.js.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).parents[2]
LIBRARY = ROOT / "src/devflow/repertoire/library"
LUAU = ROOT / "tests/luau"
RUNTIME = os.environ.get("DEVFLOW_LUAU_WEB", "")
needs_luau = pytest.mark.skipif(
    not (RUNTIME and shutil.which("node")), reason="needs node and DEVFLOW_LUAU_WEB"
)


def node(*args: str | Path) -> Any:
    done = subprocess.run(
        ["node", *map(str, args)], input="{}", capture_output=True, text=True, timeout=100
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


@needs_luau
def test_clips_play_in_roblox_as_they_do_in_the_preview() -> None:
    seen = node(LUAU / "compare.mjs", RUNTIME)
    assert seen["clips"] == 11 and seen["values"] > 12000
    assert seen["worst"] < 0.001


@needs_luau
def test_a_cutscene_runs_to_its_end_and_gives_the_camera_back() -> None:
    kit = LIBRARY / "clip-player"
    seen = node(LUAU / "scene.mjs", RUNTIME)
    scene = json.loads((kit / "scenes/clash.json").read_text(encoding="utf-8"))
    assert seen["cues"][: len(scene["cues"])] == [name for _, name in scene["cues"]]
    assert seen["shots"] >= len(scene["shots"]) - 1  # it cuts, it does not glide
    assert seen["ended"] == [True, False]
    assert seen["shown"] == 1 and seen["left"] == 0 and seen["back"]
    assert seen["widest"] > 30  # the bones of a creature follow a clip as well
    assert seen["swung"] > 10 and seen["settled"] < 0.5  # a loose tail swings, then rests


@needs_luau
def test_an_effect_plays_in_order_and_leaves_nothing_behind() -> None:
    player = LIBRARY / "effect-kit/EffectPlayer.luau"
    seen = node(LUAU / "run.mjs", RUNTIME, player, LUAU / "effects.luau")
    assert seen["said"] == ["gather", "hit", "break"]
    assert seen["most"] > 30 and seen["steps"] > 10
    assert (seen["left"], seen["films"], seen["marks"]) == (0, 0, 0)
    assert seen["clock"] == 14 and not seen["running"] and not seen["bound"]


def test_clips_are_whole() -> None:
    parts = {"LowerTorso", "UpperTorso", "Head", "HumanoidRootPart"} | {
        side + part
        for side in ("Left", "Right")
        for part in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot")
    }
    words = {None, "linear", "in", "out", "inout", "snap", "back", "hold", "smooth"}
    clips = sorted((LIBRARY / "clip-player/clips").glob("*.json"))
    assert len(clips) == 11
    for file in clips:
        clip = json.loads(file.read_text(encoding="utf-8"))
        assert set(clip["tracks"]) <= parts, file.name
        assert set(clip.get("lag", {})) <= set(clip["tracks"]), file.name
        for track in clip["tracks"].values():
            for keys in track.values():
                times = [key[0] for key in keys]
                assert times == sorted(set(times)) and times[-1] <= clip["length"], file.name
                assert all(len(key[1]) == 3 for key in keys)
                assert {key[2] if len(key) > 2 else None for key in keys} <= words
        assert all(0 <= event[0] <= clip["length"] for event in clip.get("events", []))
