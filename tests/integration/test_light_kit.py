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
TweenInfo = { new = function() return {} end }
workspace.CurrentCamera = { CFrame = CFrame.new(0, 0, 0) }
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

-- In play: time passes only when the test says so.
local beat = game:GetService("RunService").Heartbeat
local function after(seconds) beat:Fire(seconds) end
Light.set("clear-day")
Light.blend("dread", 2)
local shade, wanted = Lighting.OutdoorAmbient, Color3.fromHex(Light.moods.dread.outdoor)
out.blended = shade.R == wanted.R and shade.G == wanted.G and shade.B == wanted.B
local cave = Instance.new("Part")
cave.Size, cave.CFrame = Vector3.new(20, 20, 20), CFrame.new(100, 0, 0)
local air = Lighting:FindFirstChildOfClass("Atmosphere")
local stop = Light.zones({ { box = cave, mood = "torchlight" } }, "clear-day", 1)
out.zones = {}
for i, x in { 0, 95, 0 } do
	workspace.CurrentCamera.CFrame = CFrame.new(x, 0, 0)
	after(0.3)
	out.zones[i] = air.Density
end
stop()
workspace.CurrentCamera.CFrame = CFrame.new(95, 0, 0)
after(0.3)
out.zones[4] = air.Density
local ended = Light.day(12)
out.day = {}
for i, hour in { 0, 6, 12, 17.2, 23 } do
	rawset(workspace, "GetServerTimeNow", function() return hour / 24 * 720 end)
	after(0.2)
	out.day[i] = { Lighting.ClockTime, Lighting.Brightness }
end
ended()
part.CFrame, part.Parent = CFrame.new(95, 0, 0), workspace
local still = Light.live(workspace)
after(0.1)
out.flicker = lamp.Brightness
still()
out.rested = lamp.Brightness
Light.flash("#ffffff", 5, 0.2)
out.flashes = Lighting:FindFirstChild("LightKitFlash") == nil
Light.set("clear-day")
for _, thing in Lighting:GetChildren() do
	thing.Enabled = true -- Roblox's own start value
end
out.clean = Light.check()
local second = Instance.new("BloomEffect")
second.Enabled, second.Parent = true, Lighting
out.doubled = Light.check()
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
def test_light_changes_in_play(ran: Any) -> None:
    moods = ran["moods"]
    day, cave = moods["clear-day"]["air"]["density"], moods["torchlight"]["air"]["density"]
    assert ran["blended"]
    # In the cave its light, outside the other, and nothing any more after the end.
    assert ran["zones"] == [day, cave, day, day]
    hours = [round(hour, 3) for hour, _ in ran["day"]]
    assert hours == [0, 6, 12, 17.2, 23]
    night, dawn, noon, gold, late = (brightness for _, brightness in ran["day"])
    assert night == late == moods["moonlight"]["brightness"]
    assert noon == moods["clear-day"]["brightness"]
    assert abs(gold - moods["golden-hour"]["brightness"]) < 0.001 and night != dawn


@needs_luau
def test_lamps_live_and_the_check_finds_doubled_effects(ran: Any) -> None:
    assert ran["rested"] == 2.2 and 0 <= ran["flicker"] < 4 and ran["flashes"]
    assert not ran["clean"]
    assert len(ran["doubled"]) == 1 and "BloomEffect" in ran["doubled"][0]


@needs_luau
def test_every_mood_is_a_style_with_its_own_numbers(ran: Any) -> None:
    found = {s.id.removeprefix("light-"): s for s in styles.built_in() if s.kind == "light"}
    assert set(found) == set(ran["moods"])
    for name, style in found.items():
        mood = ran["moods"][name]
        assert f'Light.set("{name}")' in style.recipe
        assert f"ClockTime {mood['clock']:g}, Brightness {mood['brightness']:g}" in style.recipe
        assert mood["outdoor"] in style.recipe and mood["air"]["colour"] in style.recipe
