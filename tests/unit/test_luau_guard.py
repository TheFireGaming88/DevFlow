"""The search for holes a cheater can use: what it finds, and what it leaves alone."""

from __future__ import annotations

from pathlib import Path

import pytest

from devflow.orchestrator.luau_guard import check, check_folder, side

HANDLER = "R.OnServerEvent:Connect(function(player, {args})\n{body}\nend)\n"


@pytest.mark.parametrize(
    ("where", "source", "said"),
    [
        ("src/shared/Config.luau", 'local apiKey = "abcdefgh12345678XYZ"', "a key, token"),
        (
            "a.server.luau",
            'P("https://discord.com/api/webhooks/123/abcdefghijklmnopqrstuv")',
            "key",
        ),
        ("src/server/A.luau", "loadstring(text)()", "nobody has read"),
        ("src/server/A.luau", "require(1234567890)", "nobody has read"),
        ("src/shared/D.luau", 'game:GetService("DataStoreService")', "players can read"),
        ("src/server/A.luau", "local x = Ask:InvokeClient(player)", "InvokeClient"),
        ("src/client/A.luau", "Hit:FireServer(enemy, damage)", "`damage`"),
        ("src/client/A.luau", "player.leaderstats.Coins.Value += 5", "leaderstats"),
        ("src/server/A.luau", HANDLER.format(args="n", body="\tdata.coins += n"), "`n`"),
        ("src/server/A.luau", HANDLER.format(args="n", body="\th:TakeDamage(n)"), "`n`"),
        (
            "src/server/A.luau",
            "R.OnServerInvoke = function(player, kind: string)\n\tdata.kind = kind\nend",
            "`kind`",
        ),
    ],
)
def test_holes_are_found(where: str, source: str, said: str) -> None:
    (hole,) = check(where, source)
    assert said in hole.text and hole.text.startswith(where + ":")


@pytest.mark.parametrize(
    ("where", "source"),
    [
        ("src/server/A.luau", '-- loadstring(x) and apiKey = "abcdefgh12345678XYZ"'),
        ("src/server/A.luau", 'local key = Http:GetSecret("shop")'),
        ("src/server/A.luau", 'game:GetService("DataStoreService")'),
        ("src/client/A.luau", 'Buy:FireServer("Sword", Config.price)'),
        ("src/client/A.luau", 'Say:FireServer("the price")'),
        ("src/client/A.luau", "if player.leaderstats.Coins.Value == 5 then end"),
        ("src/server/A.luau", HANDLER.format(args="id", body="\tShop.buy(player, id)")),
        (
            "src/server/A.luau",
            HANDLER.format(
                args="n", body='\tif typeof(n) ~= "number" then return end\n\tdata.x = n'
            ),
        ),
        ("src/server/A.luau", HANDLER.format(args="n", body="\tlocal wanted = n")),
    ],
)
def test_sound_code_is_left_alone(where: str, source: str) -> None:
    assert check(where, source) == []


def test_the_side_comes_from_the_path() -> None:
    assert side("src/client/Main.client.luau") == "client"
    assert side("StarterGui.Shop.LocalScript") == "client"
    assert side("ServerScriptService.Server.Data") == "server"
    assert side("ReplicatedStorage.Shared.Net") == "shared"
    assert side("tools/x.luau") == ""


def test_our_own_library_is_clean_and_tests_are_skipped(tmp_path: Path) -> None:
    import devflow

    assert check_folder(Path(devflow.__file__).parent / "repertoire" / "library") == []
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "a.luau").write_text("loadstring(x)()")
    assert check_folder(tmp_path) == []
