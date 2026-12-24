"""FFmpeg and the browser: where they are, and how FFmpeg gets onto this computer.

DevFlow does not ship FFmpeg. When a video or a sound needs it and it is missing, the user
is asked, and then this one version is fetched from the Python package index, where a
published file never changes, and used only if it is byte for byte the expected one.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import platform
import shutil
import sys
import tempfile
import threading
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from devflow.core.processes import run
from devflow.desktop import find_browsers
from devflow.errors import DevFlowError

FOLDER = "tools"
_BASE = "https://files.pythonhosted.org/packages/"
_CHUNK = 1 << 20


@dataclass(frozen=True)
class Package:
    path: str
    sha256: str
    size: int


# imageio-ffmpeg 0.8.2: the published FFmpeg builds of these systems (read 2026-12-24).
PACKAGES: dict[tuple[str, str], Package] = {
    ("win32", "amd64"): Package(
        "d9/07/73b19acba7237928a8199c5526d9370b842bf51db457c4cbe835d7d2b9cd/"
        "imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl",
        "c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7",
        38_893_844,
    ),
    ("win32", "arm64"): Package(
        "7f/d3/577da0f5ad1f7baec1e7c2052bf6a837de4799b634754a36374348da0184/"
        "imageio_ffmpeg-0.8.2-py3-none-win_arm64.whl",
        "bfff5584740caa1e84375f53d3e7dc2dd12051d5c56e3bc3611c76c6e2300c76",
        37_500_044,
    ),
    ("darwin", "arm64"): Package(
        "dc/4d/6dd3d55215c69761ffcdd5042ac761cc8b70f2777f363e0e7850336523d0/"
        "imageio_ffmpeg-0.8.2-py3-none-macosx_12_0_arm64.whl",
        "113f7c0b6ea4bbc67005ddb0d8b63ed27a35b01c13c79ea9c459442f627aa4f3",
        22_625_837,
    ),
    ("linux", "x86_64"): Package(
        "5d/14/3b70aad546d18016d41ab45f41046ea0ab857a9b353fdf12f3f07a7a6f15/"
        "imageio_ffmpeg-0.8.2-py3-none-manylinux_2_28_x86_64.whl",
        "4749aa8d7c46c0c194373e97d0dba0b8cee66cd1c4fcea84a91ac37d46f79dc1",
        67_998_765,
    ),
}


class ToolMissing(DevFlowError):
    """A program this work needs is not on this computer."""


def package() -> Package | None:
    return PACKAGES.get((sys.platform, platform.machine().lower()))


def ffmpeg(home: Path) -> Path | None:
    """DevFlow's own copy first: its version is known. Then one the user installed."""
    own = home / FOLDER / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if own.is_file():
        return own
    found = shutil.which("ffmpeg")
    return Path(found) if found else None


def browsers() -> list[Path]:
    """Those that can draw a page, best first."""
    named = os.environ.get("DEVFLOW_BROWSER")
    found = [Path(named)] if named else list(dict.fromkeys(find_browsers()))
    if found:
        return found
    raise ToolMissing("no browser that can draw the page: install Microsoft Edge or Google Chrome")


def install_ffmpeg(
    home: Path,
    stop: threading.Event,
    notify: Callable[[str], None] = lambda _: None,
    *,
    source: Package | None = None,
    base: str = _BASE,
) -> Path:
    """Fetch the package, check it, take the program out of it and try it once."""
    wanted = source or package()
    if wanted is None:
        raise ToolMissing("no FFmpeg is known for this system; install it and try again")
    folder = home / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=folder, prefix=".ffmpeg-")
    try:
        digest, got = hashlib.sha256(), 0
        with (
            os.fdopen(fd, "wb") as out,
            urllib.request.urlopen(base + wanted.path, timeout=60) as r,
        ):
            while chunk := r.read(_CHUNK):
                if stop.is_set():
                    raise DevFlowError("the download was stopped")
                digest.update(chunk)
                out.write(chunk)
                got += len(chunk)
                notify(f"downloading FFmpeg: {got * 100 // wanted.size}%")
        if digest.hexdigest() != wanted.sha256:
            raise DevFlowError(
                "the FFmpeg download is not the expected file; nothing was installed"
            )
        program = folder / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
        ready = program.with_name(f"new-{program.name}")
        with zipfile.ZipFile(name) as bundle:
            inside = next(
                i
                for i in bundle.infolist()
                if i.filename.startswith("imageio_ffmpeg/binaries/ffmpeg") and i.file_size > 1e6
            )
            with bundle.open(inside) as src, ready.open("wb") as dst:
                shutil.copyfileobj(src, dst, _CHUNK)
        ready.chmod(0o755)
        if run([str(ready), "-version"], timeout=60).returncode:
            ready.unlink()
            raise DevFlowError("the downloaded FFmpeg does not run on this computer")
        os.replace(ready, program)
        return program
    except OSError as exc:
        raise DevFlowError(f"FFmpeg could not be downloaded: {exc}") from exc
    finally:
        with contextlib.suppress(OSError):
            os.unlink(name)
