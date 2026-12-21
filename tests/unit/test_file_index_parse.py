"""Languages, defined names and keyword terms of the project file index (CTX-004)."""

from __future__ import annotations

from devflow.context.file_index import language_of, symbols_in, terms_for

LUAU = """--!strict
local Players = game:GetService("Players")
export type Coin = { value: number }
type Internal = string

local function spin(part: BasePart)
end

function Coins.collect(player: Player, coin: Coin): ()
end

function Coins:reset()
end
-- function commented.out() is not a definition
"""
PY = """import os

class Shop:
    def buy(self):
        pass

        def inner():  # too deep: not a definition worth listing
            pass

async def main():
    pass
"""
TS = """import x from "y";
export default function App() {}
export const SHOP_SIZE = 3;
export interface Item { id: string }
class Cart {}
export async function* stream() {}
"""


def test_languages_and_rojo_kinds() -> None:
    assert language_of("src/shared/Math.luau") == "luau"
    assert language_of("default.project.json") == "rojo project"
    assert language_of("src/Part.model.json") == "rojo model"
    assert language_of("src/init.meta.json") == "rojo meta"
    assert language_of("package.json") == "json"
    assert language_of("README") is None and language_of("art/coin.png") is None


def test_defined_names_in_file_order() -> None:
    assert symbols_in(LUAU, "luau") == [
        "Coin",
        "Internal",
        "spin",
        "Coins.collect",
        "Coins:reset",
    ]
    assert symbols_in(PY, "python") == ["Shop", "buy", "main"]
    assert symbols_in(TS, "typescript") == ["App", "SHOP_SIZE", "Item", "Cart", "stream"]
    assert symbols_in("anything", "markdown") == [] and symbols_in(LUAU, None) == []


def test_terms_split_paths_and_names() -> None:
    terms = terms_for("src/shared/CoinPickup.server.luau", ["Coins.collectAll", "getHTTPUrl"])
    words = terms.split()
    for word in ("src", "shared", "CoinPickup", "Coin", "Pickup", "server", "luau"):
        assert word in words
    for word in ("Coins", "collectAll", "collect", "All", "getHTTPUrl", "HTTP", "Url"):
        assert word in words
