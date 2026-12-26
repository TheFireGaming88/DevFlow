"""A page of the project as a picture, a video or a sound."""

from __future__ import annotations

import base64
import subprocess
import sys
import tempfile
import wave
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path

from devflow.core.processes import end_tree, never, no_window
from devflow.errors import DevFlowError
from devflow.media.browser import Browser, start
from devflow.media.files import PICTURES, SOUNDS, VIDEOS, Places, address, served

MAX_SIDE = 3840
MAX_SECONDS = 600.0
PREVIEW = 1280  # what the model looks at; more pixels cost it tokens and show it no more
SMALL = 320  # a thumbnail as people meet it, in a list
_STILL = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}
_AUDIO = {
    ".wav": ["-c:a", "pcm_s16le"],
    ".mp3": ["-c:a", "libmp3lame", "-b:a", "256k"],
    ".ogg": ["-c:a", "libvorbis", "-q:a", "6"],
    ".m4a": ["-c:a", "aac", "-b:a", "256k"],
}
# The browser draws in sRGB; a player expects a video in BT.709. Said wrongly, colours shift.
_TO_VIDEO = "scale=out_color_matrix=bt709:out_range=tv,format={pixels}"
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
H264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", *TAGS, "-movflags", "+faststart"]
# The first canvas that the picture shows only in part.
_CUT = """(() => { for (const c of document.querySelectorAll("canvas")) {
  const r = c.getBoundingClientRect();
  if (r.width && r.left < innerWidth && r.top < innerHeight
      && (r.right > innerWidth + 2 || r.bottom > innerHeight + 2))
    return `${Math.round(r.width)} x ${Math.round(r.height)}`;
} return ""; })()"""
AAC = ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]


@dataclass
class Made:
    path: Path
    pictures: list[bytes] = field(default_factory=list)  # JPEG, for the model to look at
    notes: list[str] = field(default_factory=list)
    sound: bool = False


@dataclass(frozen=True)
class Shot:
    width: int = 1920
    height: int = 1080
    seconds: float = 0.0
    fps: int = 30
    at: float = 0.0  # the moment a still shows
    transparent: bool = False

    def checked(self, kind: str) -> Shot:
        if not (16 <= self.width <= MAX_SIDE and 16 <= self.height <= MAX_SIDE):
            raise DevFlowError(f"width and height must be between 16 and {MAX_SIDE}")
        if kind in VIDEOS and (self.width % 2 or self.height % 2):
            raise DevFlowError("a video needs an even width and height")
        if kind not in _STILL and not 0 < self.seconds <= MAX_SECONDS:
            raise DevFlowError(f"say how long it lasts: `seconds` up to {MAX_SECONDS:.0f}")
        if not 1 <= self.fps <= 60:
            raise DevFlowError("fps must be between 1 and 60")
        if self.transparent and kind in (".mp4", ".jpg", ".jpeg"):
            raise DevFlowError("that format cannot be transparent; use .png, .webm or .mov")
        return self


def render(
    places: Places,
    page: Path,
    out: Path,
    shot: Shot,
    *,
    browsers: Sequence[Path],
    ffmpeg: Callable[[], Path],
    stopped: Callable[[], bool] = never,
    notify: Callable[[str], None] = lambda _: None,
) -> Made:
    """Draw the page and write ``out``; its ending decides what is made. ``ffmpeg`` is only
    asked for when it is needed: a picture does without it."""
    kind = out.suffix.lower()
    shot = shot.checked(kind)
    program = None if kind in _STILL else ffmpeg()
    made = Made(out)
    with served(places) as base, start(browsers, stopped=stopped) as view:
        view.call(
            "Emulation.setDeviceMetricsOverride",
            width=shot.width,
            height=shot.height,
            deviceScaleFactor=1,
            mobile=False,
        )
        if shot.transparent:
            clear = {"r": 0, "g": 0, "b": 0, "a": 0}
            view.call("Emulation.setDefaultBackgroundColorOverride", color=clear)
        for name in ("clock.js", "kit.js", "drawn.js", "stage.js", "motion.js"):
            source = files("devflow.media").joinpath(name).read_text(encoding="utf-8")
            view.call("Page.addScriptToEvaluateOnNewDocument", source=source)
        opened = view.call("Page.navigate", url=address(base, places, page))
        if opened.get("errorText"):
            raise DevFlowError(f"the page did not open: {opened['errorText']}")
        view.wait_for("Page.loadEventFired")
        view.run("__devflow.ready()")
        if cut := view.run(_CUT):
            made.notes.append(
                f"a canvas of {cut} reaches beyond the picture of {shot.width} x {shot.height}: "
                "what lies outside is cut off"
            )
        if kind in _STILL:
            _still(view, out, shot, made)
        else:
            assert program is not None
            _moving(view, out, shot, made, program, stopped, notify)
        made.notes += [f"the page reported: {e}" for e in view.errors[:5]]
    return made


def _picture(view: Browser, form: str, scale: float = 1, shot: Shot | None = None) -> bytes:
    asked: dict[str, object] = {"format": form}
    if form != "png":
        asked["quality"] = 95 if scale == 1 else 80
    if shot is not None:
        size = {"width": shot.width, "height": shot.height}
        asked["clip"] = {"x": 0, "y": 0, **size, "scale": scale}
    return base64.b64decode(view.call("Page.captureScreenshot", **asked)["data"])


def _still(view: Browser, out: Path, shot: Shot, made: Made) -> None:
    step = 1000 / shot.fps
    for number in range(int(shot.at * 1000 / step)):  # what a script built up frame by frame
        view.run(f"__devflow.to({number * step}, true)")
    view.run(f"__devflow.to({shot.at * 1000})")
    out.write_bytes(_picture(view, _STILL[out.suffix.lower()]))
    longest = max(shot.width, shot.height)
    made.pictures.append(_picture(view, "jpeg", min(1, PREVIEW / longest), shot))
    if longest > 2 * SMALL:
        made.pictures.append(_picture(view, "jpeg", SMALL / longest, shot))
        made.notes.append(f"the second picture is the same at {SMALL} pixels, as in a list")


def _moving(
    view: Browser,
    out: Path,
    shot: Shot,
    made: Made,
    ffmpeg: Path,
    stopped: Callable[[], bool],
    notify: Callable[[str], None],
) -> None:
    kind = out.suffix.lower()
    with tempfile.TemporaryDirectory(prefix="devflow-render-") as tmp:
        sound = Path(tmp) / "sound.wav"
        given = view.run(f"__devflow.sound({shot.seconds})")
        if given:
            with wave.open(str(sound), "wb") as wav:
                wav.setnchannels(2)
                wav.setsampwidth(2)
                wav.setframerate(48000)
                wav.writeframes(base64.b64decode(given))
            made.sound = True
        command = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y"]
        if kind in SOUNDS:
            if not given:
                raise DevFlowError("the page defines no soundtrack(context, seconds) function")
            _finish(
                _start([*command, "-i", str(sound), *_AUDIO[kind], str(out)], tmp), tmp, stopped
            )
            return
        codec = "png" if shot.transparent else "mjpeg"
        command += ["-f", "image2pipe", "-framerate", str(shot.fps), "-c:v", codec, "-i", "-"]
        if given and kind != ".gif":
            command += ["-i", str(sound), "-shortest"]
        command += [*_video(kind, shot.transparent), str(out)]
        proc = _start(command, tmp)
        total = max(round(shot.seconds * shot.fps), 1)
        assert proc.stdin is not None
        try:
            for number in range(total):
                view.run(f"__devflow.to({number * 1000 / shot.fps})")
                try:
                    proc.stdin.write(_picture(view, "png" if shot.transparent else "jpeg"))
                except OSError:
                    break  # FFmpeg ended; what it said is read below
                if number % shot.fps == 0:
                    notify(f"drawing the video: {number * 100 // total}%")
            _finish(proc, tmp, stopped)
        finally:
            if proc.poll() is None:
                end_tree(proc)


def _video(kind: str, transparent: bool) -> list[str]:
    if kind == ".gif":
        return [
            "-vf",
            "split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse",
            "-loop",
            "0",
        ]
    if transparent and kind == ".mov":
        filters = _TO_VIDEO.format(pixels="yuva444p10le")
        return ["-vf", filters, "-c:v", "prores_ks", "-profile:v", "4444", *TAGS, *AAC]
    if kind == ".webm":
        filters = _TO_VIDEO.format(pixels="yuva420p" if transparent else "yuv420p")
        vp9 = ["-c:v", "libvpx-vp9", "-crf", "22", "-b:v", "0", "-row-mt", "1", "-cpu-used", "4"]
        return ["-vf", filters, *vp9, *TAGS, "-c:a", "libopus", "-b:a", "192k"]
    return ["-vf", _TO_VIDEO.format(pixels="yuv420p"), *H264, *AAC]


def _start(command: list[str], tmp: str) -> subprocess.Popen[bytes]:
    with (Path(tmp) / "said.txt").open("wb") as said:
        return subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=said,
            creationflags=no_window(),
            start_new_session=sys.platform != "win32",
        )


def _finish(proc: subprocess.Popen[bytes], tmp: str, stopped: Callable[[], bool]) -> None:
    if proc.stdin is not None:
        with suppress(OSError):
            proc.stdin.close()
    while True:
        try:
            code = proc.wait(0.2)
            break
        except subprocess.TimeoutExpired:
            if stopped():
                end_tree(proc)
                raise DevFlowError("stopped") from None
    if code:
        said = (Path(tmp) / "said.txt").read_text(encoding="utf-8", errors="replace").strip()
        raise DevFlowError(f"FFmpeg could not write the file: {said[-1500:]}")


__all__ = ["AAC", "H264", "PICTURES", "TAGS", "Made", "Shot", "render"]
