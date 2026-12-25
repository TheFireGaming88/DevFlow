"""A server that is busy for a moment is asked again; any other answer is final."""

from __future__ import annotations

import hashlib
import io
import threading
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from devflow.core import downloads
from devflow.errors import DevFlowError
from devflow.media import tools
from devflow.skills import sources

URL = "https://raw.githubusercontent.com/o/r/c/SKILL.md"


class Server:
    """Answers with the given codes in turn, then with the content."""

    def __init__(self, *codes: int) -> None:
        self.codes = list(codes)
        self.asked = 0

    def __call__(self, request: Any, timeout: float = 0) -> io.BytesIO:
        self.asked += 1
        if self.codes:
            raise urllib.error.HTTPError(URL, self.codes.pop(0), "no", Message(), None)
        return io.BytesIO(b"content")

    open = __call__


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    waits: list[float] = []
    monkeypatch.setattr(downloads.time, "sleep", waits.append)
    return waits


def test_a_skill_is_read_although_github_is_busy_at_first(
    monkeypatch: pytest.MonkeyPatch, no_waiting: list[float]
) -> None:
    server = Server(503, 502)
    monkeypatch.setattr(sources, "_opener", server)
    assert sources.fetch(URL, None, 100) == b"content"
    assert server.asked == 3 and no_waiting == list(downloads.WAITS)


@pytest.mark.parametrize(
    ("codes", "asked"), [((404,), 1), ((429,), 1), ((403,), 1), ((503, 503, 503, 503), 3)]
)
def test_it_does_not_insist(
    monkeypatch: pytest.MonkeyPatch, codes: tuple[int, ...], asked: int
) -> None:
    server = Server(*codes)
    monkeypatch.setattr(sources, "_opener", server)
    with pytest.raises(sources.SourceError, match=str(codes[0])):
        sources.fetch(URL, None, 100)
    assert server.asked == asked


def test_without_a_connection_nothing_is_waited_for(
    monkeypatch: pytest.MonkeyPatch, no_waiting: list[float]
) -> None:
    def offline(*_: Any, **__: Any) -> Any:
        raise urllib.error.URLError("no such host")

    monkeypatch.setattr(sources, "_opener", type("Offline", (), {"open": staticmethod(offline)}))
    with pytest.raises(sources.SourceError, match="did not answer"):
        sources.fetch(URL, None, 100)
    assert not no_waiting


def test_the_tools_for_videos_are_fetched_the_same_way(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    server = Server(503)
    monkeypatch.setattr(urllib.request, "urlopen", server)
    wanted = tools.Package("x.whl", hashlib.sha256(b"content").hexdigest(), len(b"content"))
    got = tools._download(URL, wanted, tmp_path, "FFmpeg", threading.Event(), lambda _: None)
    assert got.read_bytes() == b"content" and server.asked == 2
    monkeypatch.setattr(urllib.request, "urlopen", Server(404))
    with pytest.raises(DevFlowError, match="FFmpeg could not be downloaded"):
        tools._download(URL, wanted, tmp_path, "FFmpeg", threading.Event(), lambda _: None)


@pytest.mark.parametrize("code", [503, 429])
def test_a_file_comes_from_the_api_while_the_file_host_is_busy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, code: int
) -> None:
    asked: list[tuple[str, str | None]] = []

    def answer(request: urllib.request.Request, timeout: float = 0) -> io.BytesIO:
        asked.append((request.full_url, request.get_header("Accept")))
        if request.host == "raw.githubusercontent.com":
            raise urllib.error.HTTPError(request.full_url, code, "no", Message(), None)
        return io.BytesIO(b"content")

    monkeypatch.setattr(sources, "_opener", type("O", (), {"open": staticmethod(answer)}))
    sha = sources.blob_sha(b"content")
    catalog = sources.Catalog(tmp_path)
    assert catalog.blob("o/r", "c" * 40, "SKILL.md", sha) == b"content"
    api = f"https://api.github.com/repos/o/r/git/blobs/{sha}"
    assert asked[-1] == (api, "application/vnd.github.raw+json")
    with pytest.raises(sources.SourceError, match="not the file in the repository"):
        catalog.blob("o/r", "c" * 40, "SKILL.md", sources.blob_sha(b"reviewed"))


def test_a_missing_file_is_not_looked_for_elsewhere(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    server = Server(404)
    monkeypatch.setattr(sources, "_opener", server)
    with pytest.raises(sources.SourceError, match="404"):
        sources.Catalog(tmp_path).blob("o/r", "c" * 40, "SKILL.md", "a" * 40)
    assert server.asked == 1


def test_both_ways_busy_is_said_with_the_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sources, "_opener", Server(*[503] * 6))
    with pytest.raises(sources.SourceError, match=r"^SKILL.md: .*503; .*503$"):
        sources.Catalog(tmp_path).blob("o/r", "c" * 40, "SKILL.md", "a" * 40)
