"""The library's LightKit beside a stand-in of Roblox, and the styles that name its moods.

Needs Node and luau-web like the tests of WorldKit. It shows that the module runs and what it
sets, not how Studio draws it.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

import devflow
from devflow.repertoire import styles

LUAU = Path(__file__).parents[1] / "luau"
KIT = Path(devflow.__file__).parent / "repertoire" / "library" / "light-kit"
needs_luau = pytest.mark.skipif(
    not (os.environ.get("DEVFLOW_LUAU_WEB") and shutil.which("node")),
    reason="DEVFLOW_LUAU_WEB names no luau-web",
)
SCRIPT = """
local Light, Lighting = need("Light"), game:GetService("Lighting")
local HttpService = game:GetService("HttpService")
local out = { moods = Light.moods, set = {} }
for name in Light.moods do
	Light.set(name)
	local air, effects = Lighting:FindFirstChildOfClass("Atmosphere"), 0
	for _, thing in Lighting:GetChildren() do
		effects += if string.sub(thing.Name, 1, 8) == "LightKit" then 1 else 0
	end
	out.set[name] = { clock = Lighting.ClockTime, density = air.Density, effects = effects }
end
local changed = Light.mood("storm", { exposure = 0.5, air = { haze = 1 } })
local air = changed.air
out.changed = { changed.exposure, air.haze, air.density, Light.moods.storm.air.haze }
local part = Instance.new("Part")
local lamp = Light.lamp(part, "torch", { colour = "#ff0000" })
out.lamp = { lamp.ClassName, lamp.Range, lamp.Shadows }
return HttpService:JSONEncode(out)
"""


@pytest.fixture(scope="module")
def ran(tmp_path_factory: pytest.TempPathFactory) -> Any:
    script = tmp_path_factory.mktemp("light") / "script.luau"
    script.write_text(SCRIPT, encoding="utf-8")
    command = ["node", str(LUAU / "run.mjs"), os.environ["DEVFLOW_LUAU_WEB"]]
    done = subprocess.run(
        [*command, str(KIT / "Light.luau"), str(script)],
        input="",
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@needs_luau
def test_every_mood_can_be_set_again_and_again(ran: Any) -> None:
    assert len(ran["moods"]) == len(ran["set"]) == 15
    for name, mood in ran["moods"].items():
        now = ran["set"][name]
        assert now["clock"] == mood["clock"] and now["density"] == mood["air"]["density"]
        assert now["effects"] == 4, "effects added up"
        # What the guide asks for: limits after which a picture falls apart.
        assert mood["grade"]["contrast"] <= 0.2 and mood["grade"]["saturation"] <= 0.25
        assert mood["bloom"]["intensity"] <= 1 and mood["lamp"].startswith("#")


@needs_luau
def test_single_values_change_without_touching_the_mood(ran: Any) -> None:
    storm = ran["moods"]["storm"]["air"]
    assert ran["changed"] == [0.5, 1, storm["density"], storm["haze"]]
    assert ran["lamp"] == ["PointLight", 22, True]


@needs_luau
def test_every_mood_is_a_style_with_its_own_numbers(ran: Any) -> None:
    found = {s.id.removeprefix("light-"): s for s in styles.built_in() if s.kind == "light"}
    assert set(found) == set(ran["moods"])
    for name, style in found.items():
        mood = ran["moods"][name]
        assert f'Light.set("{name}")' in style.recipe
        assert f"ClockTime {mood['clock']:g}, Brightness {mood['brightness']:g}" in style.recipe
        assert mood["outdoor"] in style.recipe and mood["air"]["colour"] in style.recipe
