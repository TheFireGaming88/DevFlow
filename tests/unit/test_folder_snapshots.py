"""Snapshots of folders without git: what they see, keep, put back and clean up."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from devflow.errors import GitError
from devflow.vcs import folder
from devflow.vcs.folder import FolderSnapshots, clean_up


@pytest.fixture
def work(tmp_path: Path) -> Path:
    root = tmp_path / "work"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.luau").write_bytes(b"one\r\ntwo\r\n")
    (root / "model.mb").write_bytes(b"\0binary")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "x.js").write_text("x")
    return root


def _aside(snaps: FolderSnapshots) -> Path:
    return snaps.store.parent / "aside"


def _snaps(work: Path) -> FolderSnapshots:
    return FolderSnapshots(work, work.parent / "home" / "undo")


def test_changed_added_and_deleted_files_go_back_byte_for_byte(work: Path) -> None:
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    (work / "src" / "a.luau").write_bytes(b"one\r\nTWO\r\n")
    (work / "model.mb").unlink()
    (work / "new" / "deep").mkdir(parents=True)
    (work / "new" / "deep" / "b.txt").write_text("b")
    (work / "node_modules" / "x.js").write_text("y")  # installed packages are not followed
    after = _snaps(work).snapshot_tree()
    changes = snaps.tree_changes(before, after)
    assert [(c.status, c.path) for c in changes] == [
        ("D", "model.mb"),
        ("A", "new/deep/b.txt"),
        ("M", "src/a.luau"),
    ]
    patch, cut = snaps.tree_patch(before, after, max_bytes=10_000)
    assert "-two" in patch and "+TWO" in patch and not cut
    assert "Binary files a/model.mb and b/model.mb differ" in patch
    assert "+b\n\\ No newline at end of file" in patch
    assert snaps.tree_patch(before, after, max_bytes=20)[1]

    assert len(snaps.restore(before, changes, _aside(snaps))) == 3
    assert (work / "src" / "a.luau").read_bytes() == b"one\r\ntwo\r\n"
    assert (work / "model.mb").read_bytes() == b"\0binary"
    assert not (work / "new" / "deep" / "b.txt").exists()
    assert snaps.tree_changes(before, snaps.snapshot_tree()) == []


def test_a_change_of_the_same_size_right_after_a_snapshot_is_seen(work: Path) -> None:
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    path = work / "src" / "a.luau"
    info = path.stat()
    path.write_bytes(b"ONE\r\ntwo\r\n")
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
    changes = snaps.tree_changes(before, snaps.snapshot_tree())
    assert [c.path for c in changes] == ["src/a.luau"]


def test_unchanged_files_are_not_read_again(work: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    long_ago = time.time_ns() - 60 * 10**9
    for path in (work / "src" / "a.luau", work / "model.mb"):
        os.utime(path, ns=(long_ago, long_ago))
    snaps = _snaps(work)
    before = snaps.snapshot_tree()

    def no_read(self: Path) -> bytes:
        assert "work" not in self.parts, f"{self} was read again"
        return original(self)

    original = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", no_read)
    assert snaps.snapshot_tree() == before


def test_a_file_too_big_for_a_copy_stops_the_undo_before_it_starts(
    work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(folder, "MAX_FILE_BYTES", 9)
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    (work / "src" / "a.luau").write_bytes(b"something else")
    (work / "model.mb").write_bytes(b"new")
    changes = snaps.tree_changes(before, snaps.snapshot_tree())
    assert {c.path for c in changes} == {"model.mb", "src/a.luau"}
    with pytest.raises(GitError, match=r"no copy was kept .*: src/a\.luau"):
        snaps.restore(before, changes, _aside(snaps))
    assert (work / "model.mb").read_bytes() == b"new"


def test_devflows_own_data_is_never_part_of_a_snapshot(work: Path) -> None:
    home = work / "devflow-home"
    snaps = FolderSnapshots(work, home / "undo")
    home.mkdir()
    (home / "devflow.db").write_text("1")
    before = snaps.snapshot_tree()
    (home / "devflow.db").write_text("22")
    assert snaps.tree_changes(before, snaps.snapshot_tree()) == []


def test_clean_up_removes_only_what_no_recent_snapshot_holds(work: Path) -> None:
    snaps = _snaps(work)
    old = snaps.snapshot_tree()
    (work / "model.mb").write_bytes(b"\0newer")
    new = snaps.snapshot_tree()
    assert clean_up(snaps.store) == 0
    long_ago = time.time() - 40 * 86400
    os.utime(snaps.store / "trees" / old, (long_ago, long_ago))
    for path in (snaps.store / "objects").glob("*/*"):
        os.utime(path, (long_ago, long_ago))
    assert clean_up(snaps.store) == 1
    assert len(list((snaps.store / "objects").glob("*/*"))) == 2  # those of ``new``
    with pytest.raises(GitError, match="no longer has a copy"):
        snaps.tree_changes(old, new)
    assert snaps.tree_changes(new, snaps.snapshot_tree()) == []


@pytest.mark.skipif(os.name == "nt", reason="links need rights on Windows")
def test_links_and_the_executable_mark_go_back(work: Path) -> None:
    script = work / "run.sh"
    script.write_text("#!/bin/sh\n")
    script.chmod(0o755)
    (work / "link").symlink_to("run.sh")
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    script.chmod(0o644)
    (work / "link").unlink()
    (work / "link").write_text("a file now")
    changes = snaps.tree_changes(before, snaps.snapshot_tree())
    snaps.restore(before, changes, _aside(snaps))
    assert (work / "link").is_symlink() and os.readlink(work / "link") == "run.sh"
    assert os.access(script, os.X_OK)


def test_a_rename_that_changes_only_the_case_goes_back(work: Path) -> None:
    """On Windows and macOS both names are the same file."""
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    (work / "src" / "a.luau").rename(work / "src" / "A.luau")
    after = snaps.snapshot_tree()
    changes = snaps.tree_changes(before, after)
    assert sorted((c.status, c.path) for c in changes) == [("A", "src/A.luau"), ("D", "src/a.luau")]
    snaps.restore(before, changes, _aside(snaps))
    assert [p.name for p in (work / "src").iterdir()] == ["a.luau"]
    assert (work / "src" / "a.luau").read_bytes() == b"one\r\ntwo\r\n"


def test_a_file_replaced_by_a_folder_and_a_read_only_one_go_back(work: Path) -> None:
    (work / "config").write_text("old")
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    (work / "config").unlink()
    (work / "config" / "deep").mkdir(parents=True)
    (work / "config" / "deep" / "a.json").write_text("{}")
    (work / "model.mb").write_bytes(b"new")
    (work / "model.mb").chmod(0o444)
    snaps.restore(before, snaps.tree_changes(before, snaps.snapshot_tree()), _aside(snaps))
    assert (work / "config").read_text() == "old"
    assert (work / "model.mb").read_bytes() == b"\0binary"


def test_a_file_that_is_being_saved_is_never_kept_by_half(
    work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(folder.time, "sleep", lambda _: None)
    place = work / "place.rbxl"
    place.write_bytes(b"x" * 100)
    read = Path.read_bytes
    saves = [b"x" * 40, b"x" * 300]  # another program writes while the snapshot reads

    def reading(self: Path) -> bytes:
        data = read(self)
        if self == place and saves:
            place.write_bytes(saves.pop(0))
        return data

    snaps = _snaps(work)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", reading)
        before = snaps.snapshot_tree()
    place.write_bytes(b"changed by the task")
    snaps.restore(before, snaps.tree_changes(before, snaps.snapshot_tree()), _aside(snaps))
    assert place.read_bytes() == b"x" * 300


def test_a_stored_copy_that_a_power_cut_emptied_is_written_again(work: Path) -> None:
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    for path in (snaps.store / "objects").glob("*/*"):
        path.write_bytes(b"")
    assert snaps.snapshot_tree() == before
    (work / "model.mb").unlink()
    snaps.restore(before, snaps.tree_changes(before, snaps.snapshot_tree()), _aside(snaps))
    assert (work / "model.mb").read_bytes() == b"\0binary"


def test_what_an_undo_took_away_is_kept_for_a_while(work: Path) -> None:
    snaps = _snaps(work)
    before = snaps.snapshot_tree()
    (work / "new.rbxl").write_bytes(b"new")
    (work / "model.mb").write_bytes(b"later")
    taken = snaps.store / folder.TAKEN / "task_1"
    snaps.restore(before, snaps.tree_changes(before, snaps.snapshot_tree()), taken)
    assert not (work / "new.rbxl").exists()
    kept = {p.name: p.read_bytes() for p in taken.rglob("*") if p.is_file()}
    assert kept == {"new.rbxl": b"new", "model.mb": b"later"}
    folder.clean_up(snaps.store)
    assert taken.is_dir()
    old = time.time() - 31 * 86400
    os.utime(taken, (old, old))
    folder.clean_up(snaps.store)
    assert not taken.exists()
