"""FFmpeg, the listening tools and the browser: where they are, and how they get onto this
computer.

DevFlow does not ship them. When a video or a sound needs them and they are missing, the user
is asked, and then one fixed version is fetched, from the Python package index or, for the
models, from Hugging Face at one fixed revision, and used only if it is byte for byte the
expected one.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import platform
import re
import shutil
import sys
import tempfile
import threading
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from devflow.core.downloads import open_url
from devflow.core.processes import run
from devflow.desktop import find_browsers
from devflow.errors import DevFlowError
from devflow.media.hear import Listener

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


def _download(
    url: str,
    wanted: Package,
    folder: Path,
    what: str,
    stop: threading.Event,
    notify: Callable[[str], None],
) -> Path:
    """The file, only if it is byte for byte the expected one. The caller removes it."""
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=folder, prefix=".download-")
    try:
        digest, got = hashlib.sha256(), 0
        with os.fdopen(fd, "wb") as out, open_url(urllib.request.urlopen, url, 60) as r:
            while chunk := r.read(_CHUNK):
                if stop.is_set():
                    raise DevFlowError("the download was stopped")
                digest.update(chunk)
                out.write(chunk)
                got += len(chunk)
                notify(f"downloading {what}: {got * 100 // wanted.size}%")
        if digest.hexdigest() != wanted.sha256:
            raise DevFlowError(
                f"the {what} download is not the expected file; nothing was installed"
            )
        return Path(name)
    except BaseException as exc:
        with contextlib.suppress(OSError):
            os.unlink(name)
        if isinstance(exc, OSError):
            raise DevFlowError(f"{what} could not be downloaded: {exc}") from exc
        raise


def _take(bundle: zipfile.ZipFile, inside: zipfile.ZipInfo, to: Path) -> None:
    ready = to.with_name(f"new-{to.name}")
    with bundle.open(inside) as src, ready.open("wb") as dst:
        shutil.copyfileobj(src, dst, _CHUNK)
    ready.chmod(0o755)
    os.replace(ready, to)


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
    name = _download(base + wanted.path, wanted, folder, "FFmpeg", stop, notify)
    program = folder / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    trial = program.with_name(f"trial-{program.name}")
    try:
        with zipfile.ZipFile(name) as bundle:
            inside = next(
                i
                for i in bundle.infolist()
                if i.filename.startswith("imageio_ffmpeg/binaries/ffmpeg") and i.file_size > 1e6
            )
            _take(bundle, inside, trial)
        if run([str(trial), "-version"], timeout=60).returncode:
            trial.unlink()
            raise DevFlowError("the downloaded FFmpeg does not run on this computer")
        os.replace(trial, program)
        return program
    except OSError as exc:
        raise DevFlowError(f"FFmpeg could not be installed: {exc}") from exc
    finally:
        with contextlib.suppress(OSError):
            name.unlink()


# --- listening ------------------------------------------------------------------------------

# sherpa-onnx 2.0.4 (Apache 2.0): its programs, and the library they share (read 2026-12-24).
LISTENERS: dict[tuple[str, str], tuple[Package, Package]] = {
    ("win32", "amd64"): (
        Package(
            "5e/bf/f3b28c07d853841d163e5e9a4b4b8fbdf12fae46ac27709b1830ad52ab0b/"
            "sherpa_onnx_bin-2.0.4-py3-none-win_amd64.whl",
            "9e5f3b53046bcc065a6ea8bd8624b754515b2b7a43c94c66616df0c15488ba3d",
            28_743_711,
        ),
        Package(
            "17/1c/c257f40d17c228c627961f7d65fbb2aa4397c7393cb6779b99eeb32f9947/"
            "sherpa_onnx_core-2.0.4-py3-none-win_amd64.whl",
            "c4ae7a06bedc35b52f1278c2dbddd5d33758ae0573a11357bcf87577c8502574",
            18_346_926,
        ),
    ),
    ("win32", "arm64"): (
        Package(
            "39/02/8d29ce9cc0fe1946198fe92bb2a49ce74958e8bb47ec8f1a9205bf0c8cbc/"
            "sherpa_onnx_bin-2.0.4-py3-none-win_arm64.whl",
            "39e09427a7c6d46f106fc67ec92381a6fec620d6b564151f680646ffb23f5923",
            26_779_756,
        ),
        Package(
            "3c/de/545af9003993f8e0ba6b282c35dfe3c239e9527a8641ee48c0a28ac8da17/"
            "sherpa_onnx_core-2.0.4-py3-none-win_arm64.whl",
            "426811f4dccde002b962a422e4baa77e17f4089f3eac018621fc0d8701244d43",
            17_480_540,
        ),
    ),
    ("darwin", "arm64"): (
        Package(
            "4e/d9/83250c1db04525a92cc3cc2fe09de92a2f28b8e3a1d81442b3bd4e00e1da/"
            "sherpa_onnx_bin-2.0.4-py3-none-macosx_11_0_arm64.whl",
            "27c2da777f08037356a086182057995a109bdf064dcede5f502fd42cde2720f9",
            24_253_379,
        ),
        Package(
            "23/9b/28d6b76762ced68a3f90328b14117edece2e833f276526b4ef24a1d1197e/"
            "sherpa_onnx_core-2.0.4-py3-none-macosx_11_0_arm64.whl",
            "e5ee190b0ec1ffb00b8bacb1b4b3aed1ad6ae4d4d16b9a4f245244cfe9c18e4a",
            10_553_817,
        ),
    ),
    ("linux", "x86_64"): (
        Package(
            "5f/40/d38c70d2564bc5b272c615e4d5bb1de6b14870ec7833ea5b4cfcf3f0ae69/"
            "sherpa_onnx_bin-2.0.4-py3-none-manylinux2014_x86_64.whl",
            "6d833cf1226f5686b4a885eb22c774b9ed2c5b708b37cc02fb0e8f6e4219de0e",
            36_862_472,
        ),
        Package(
            "eb/49/72fc824414b42d3f0729f9b6ed7f43c1c506b085b0f927f6217ebcbe6c02/"
            "sherpa_onnx_core-2.0.4-py3-none-manylinux2014_x86_64.whl",
            "085a997fd0d12f1b0dcc98c72dfeed8127be31d88399fb28122c524cb4585698",
            11_797_675,
        ),
    ),
}
_MODELS = "https://huggingface.co/"
_TAGGER = (
    "k2-fsa/sherpa-onnx-zipformer-small-audio-tagging-2024-04-15/resolve/"
    "c24f9d0fdf7d0b8c0c4f9733aa0cac51fda10c95/"
)
_WHISPER = "csukuangfj/sherpa-onnx-whisper-small/resolve/8f3c18b358db4d1f2fc1eae49d75cd20989e4309/"
# The names of 527 kinds of sound (Apache 2.0), and Whisper small (MIT) for speech.
SOUND_MODEL = {
    "sounds.onnx": Package(
        _TAGGER + "model.int8.onnx",
        "69304b8a1b96bbe6b7d16c24079f0732c65faf3568a14cb82a8238c709afe76c",
        27_038_066,
    ),
    "sounds.csv": Package(
        _TAGGER + "class_labels_indices.csv",
        "cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429",
        14_675,
    ),
}
SPEECH_MODEL = {
    "speech-encoder.onnx": Package(
        _WHISPER + "small-encoder.int8.onnx",
        "4cbe7b22fa9026b843b60a68640c747de05bafb1a11b57edc0e66c232d9f33a9",
        112_442_483,
    ),
    "speech-decoder.onnx": Package(
        _WHISPER + "small-decoder.int8.onnx",
        "acad50b5c782696e91b55914cc5ab4f756f1532f76e22aa6fc615f39fb69a8ee",
        262_226_114,
    ),
    "speech-tokens.txt": Package(
        _WHISPER + "small-tokens.txt",
        "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
        816_730,
    ),
}
AGREED = "listening-agreed"  # the user said yes to all of it, the speech model included


def _exe(name: str) -> str:
    return f"{name}.exe" if sys.platform == "win32" else name


def listener(home: Path) -> Listener | None:
    folder = home / FOLDER / "listen"
    found = Listener(
        tagger=folder / _exe("sherpa-onnx-offline-audio-tagging"),
        model=folder / "sounds.onnx",
        labels=folder / "sounds.csv",
        writer=folder / _exe("sherpa-onnx-offline"),
        speech=(
            folder / "speech-encoder.onnx",
            folder / "speech-decoder.onnx",
            folder / "speech-tokens.txt",
        ),
    )
    needed = (found.tagger, found.model, found.labels, found.writer)
    return found if all(p.is_file() for p in needed) else None


def listening_size(*, speech: bool) -> int | None:
    """What there is to download, in bytes; None: this system has no such programs."""
    programs = LISTENERS.get((sys.platform, platform.machine().lower()))
    if programs is None:
        return None
    models = SPEECH_MODEL if speech else SOUND_MODEL
    return sum(p.size for p in models.values()) + (0 if speech else sum(p.size for p in programs))


def install_listener(
    home: Path, stop: threading.Event, notify: Callable[[str], None] = lambda _: None
) -> Listener:
    """The two programs, the library they share and the sound model; tried once."""
    programs = LISTENERS.get((sys.platform, platform.machine().lower()))
    if programs is None:
        raise ToolMissing("no listening programs are known for this system")
    folder = home / FOLDER / "listen"
    wanted = [_exe("sherpa-onnx-offline-audio-tagging"), _exe("sherpa-onnx-offline")]
    libraries = ("onnxruntime.dll", "libonnxruntime.so", "libonnxruntime.dylib")
    for source in programs:
        name = _download(_BASE + source.path, source, folder, "the listening tools", stop, notify)
        try:
            with zipfile.ZipFile(name) as bundle:
                for inside in bundle.infolist():
                    file = inside.filename.rpartition("/")[2]
                    library = file in libraries or re.fullmatch(
                        r"libonnxruntime[\d.]*\.dylib", file
                    )
                    if (file in wanted or library) and inside.file_size > 1000:
                        _take(bundle, inside, folder / file)
        except (OSError, zipfile.BadZipFile) as exc:
            raise DevFlowError(f"the listening tools could not be installed: {exc}") from exc
        finally:
            with contextlib.suppress(OSError):
                name.unlink()
    _models(SOUND_MODEL, folder, "the sound model", stop, notify)
    found = listener(home)
    tried = run([str(found.tagger), "--help"], timeout=60) if found else None
    if found is None or tried is None or b"zipformer" not in tried.stderr + tried.stdout:
        raise DevFlowError("the downloaded listening tools do not run on this computer")
    return found


def install_speech(
    home: Path, stop: threading.Event, notify: Callable[[str], None] = lambda _: None
) -> None:
    _models(SPEECH_MODEL, home / FOLDER / "listen", "the speech model", stop, notify)


def _models(
    files: dict[str, Package],
    folder: Path,
    what: str,
    stop: threading.Event,
    notify: Callable[[str], None],
) -> None:
    for name, source in files.items():
        if not (folder / name).is_file():
            got = _download(_MODELS + source.path, source, folder, what, stop, notify)
            os.replace(got, folder / name)
