"""The project file index and the files it adds to a run's context (CTX-004)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ContextSettings
from devflow.context.builder import ContextBuilder
from devflow.context.file_index import refresh
from devflow.storage.repositories import project_files as files_repo
from devflow.storage.repositories import projects as projects_repo
from tests.integration.test_cli_runtimes import run

COIN = """--!strict
local Coins = {}

function Coins.collect(player: Player)
end

return Coins
"""


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _game(root: Path, *, git: bool = True) -> Path:
    for d in ("src/server", "src/shared", "Packages", "node_modules/x", ".cache"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "src/server/CoinPickup.server.luau").write_text(COIN)
    (root / "src/shared/Math.luau").write_text("local M = {}\nfunction M.add() end\nreturn M\n")
    (root / "Packages/Promise.lua").write_text("function Promise.new() end\n")
    (root / "node_modules/x/index.js").write_text("export function x() {}\n")
    (root / ".cache/blob.bin").write_bytes(b"\0" * 10)
    (root / "build.log").write_text("noise\n")
    (root / "art.bin").write_bytes(b"\0binary")
    if git:
        (root / ".gitignore").write_text("build.log\n")
        _git(root, "init", "-q")
        _git(root, "add", "src", ".gitignore")
        _git(root, "commit", "-q", "-m", "init")
        (root / "src/shared/Draft.luau").write_text("function Draft.idea() end\n")  # untracked
    return root


def _project(ctx: AppContext, root: Path) -> str:
    with ctx.db.transaction() as conn:
        return projects_repo.create(conn, "game", root_path=str(root)).id


def _paths(ctx: AppContext, project_id: str) -> list[str]:
    with ctx.db.read() as conn:
        return [f.path for f in files_repo.listing(conn, project_id)[1]]


def test_git_listing_incremental_refresh_and_removal(home: Path, tmp_path: Path) -> None:
    ctx = initialize(home)[0]
    root = _game(tmp_path / "game")
    pid = _project(ctx, root)

    stats = refresh(ctx.db, pid, root)
    assert stats.source == "git" and stats.added == stats.total
    # Tracked and untracked files; not ignored ones, installed Packages or node_modules.
    assert _paths(ctx, pid) == [
        ".cache/blob.bin",
        ".gitignore",
        "art.bin",
        "src/server/CoinPickup.server.luau",
        "src/shared/Draft.luau",
        "src/shared/Math.luau",
    ]
    with ctx.db.read() as conn:
        (coin,) = files_repo.search(conn, pid, "make coin pickups spin")
        assert coin.path == "src/server/CoinPickup.server.luau"
        assert coin.language == "luau" and coin.symbols == ["Coins.collect"]
        (art,) = [f for f in files_repo.listing(conn, pid)[1] if f.path == "art.bin"]
        assert art.symbols == [] and art.language is None

    again = refresh(ctx.db, pid, root)
    assert (again.added, again.updated, again.removed) == (0, 0, 0)

    coin_file = root / "src/server/CoinPickup.server.luau"
    coin_file.write_text(COIN.replace("collect", "collectAll"))
    os.utime(coin_file, ns=(1, 1))  # a different mtime even on coarse clocks
    (root / "src/shared/Math.luau").unlink()
    stats = refresh(ctx.db, pid, root)
    assert (stats.added, stats.updated, stats.removed) == (0, 1, 1)
    with ctx.db.read() as conn:
        assert files_repo.search(conn, pid, "math add") == []  # gone from the keyword index
        (coin,) = files_repo.search(conn, pid, "collect all coins")
        assert coin.symbols == ["Coins.collectAll"]
        orphans = conn.execute(
            "SELECT COUNT(*) FROM project_files_fts"
            " WHERE rowid NOT IN (SELECT id FROM project_files)"
        ).fetchone()[0]
        assert orphans == 0


def test_folder_without_git_is_walked(home: Path, tmp_path: Path) -> None:
    ctx = initialize(home)[0]
    root = _game(tmp_path / "plain", git=False)
    pid = _project(ctx, root)
    stats = refresh(ctx.db, pid, root)
    assert stats.source == "walk"
    # Hidden folders, Packages and node_modules are skipped; nothing is ignored by git here.
    assert _paths(ctx, pid) == [
        "art.bin",
        "build.log",
        "src/server/CoinPickup.server.luau",
        "src/shared/Math.luau",
    ]
    stats = refresh(ctx.db, pid, root, max_files=2)
    assert stats.truncated and stats.total == 2


def test_context_names_matching_files_and_refreshes_first(home: Path, tmp_path: Path) -> None:
    ctx = initialize(home)[0]
    root = _game(tmp_path / "game")
    pid = _project(ctx, root)
    builder = ContextBuilder(ctx.db, ctx.settings.context)

    pack = builder.build(
        "Make the coin pickup also play a sound", project_id=pid, conversation_id=None
    )
    (section,) = [s for s in pack.sections if s.name == "project_files"]
    assert "- src/server/CoinPickup.server.luau (luau): Coins.collect" in section.text
    assert "open them before relying on this" in section.text

    (root / "src/shared/SoundPlayer.luau").write_text("function Sound.play() end\n")
    pack = builder.build("which sound player plays it", project_id=pid, conversation_id=None)
    assert "src/shared/SoundPlayer.luau" in pack.text  # indexed during this build

    pack = builder.build("hello there", project_id=pid, conversation_id=None)
    assert not [s for s in pack.sections if s.name == "project_files"]
    off = ContextBuilder(ctx.db, ContextSettings(max_file_items=0))
    pack = off.build("coin pickup", project_id=pid, conversation_id=None)
    assert "CoinPickup" not in pack.text


def test_cli_project_files(capsys: pytest.CaptureFixture[str], home: Path, tmp_path: Path) -> None:
    root = _game(tmp_path / "game")
    assert run(capsys, "init")[0] == 0
    assert run(capsys, "project", "add", "game", "--path", str(root))[0] == 0
    code, out, err = run(capsys, "project", "files", "game")
    assert code == 0, err
    assert "6 file(s) indexed from git" in out
    assert "src/server/CoinPickup.server.luau (luau): Coins.collect" in out
    code, out, _ = run(capsys, "project", "files", "game", "--query", "coin pickup", "--json")
    data = json.loads(out)
    assert [f["path"] for f in data["files"]] == ["src/server/CoinPickup.server.luau"]
    assert data["source"] == "git" and data["truncated"] is False
    code, out, _ = run(capsys, "project", "files", "game", "--query", "zzzz qqqq")
    assert "no file matches" in out
