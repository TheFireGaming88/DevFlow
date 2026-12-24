"""Looking at a finished video, sound or picture: frames to see and numbers to trust."""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from devflow.core.processes import never, run
from devflow.errors import DevFlowError
from devflow.media.files import PICTURES

LIMIT = 900.0  # seconds FFmpeg may take for one look
MAX_FRAMES = 30


@dataclass(frozen=True)
class Info:
    seconds: float | None
    width: int | None
    height: int | None
    fps: float | None
    video: str | None
    audio: str | None

    @property
    def text(self) -> str:
        parts = []
        if self.width:
            parts.append(f"{self.width}x{self.height}")
        if self.seconds is not None:
            parts.append(f"{self.seconds:.2f} s")
        if self.fps and self.seconds is not None:
            parts.append(f"{self.fps:g} fps")
        parts += [p for p in (self.video, self.audio) if p]
        return ", ".join(parts) or "nothing FFmpeg can read"


def call(
    ffmpeg: Path, *args: str, stopped: Callable[[], bool] = never, limit: float = LIMIT
) -> tuple[int, str]:
    """(exit code, what FFmpeg said)."""
    done = run([str(ffmpeg), "-hide_banner", *args], timeout=limit, stopped=stopped)
    return done.returncode, done.stderr.decode("utf-8", "replace")


def probe(ffmpeg: Path, path: Path) -> Info:
    _, said = call(ffmpeg, "-i", str(path), limit=60)
    if "Input #0" not in said:
        raise DevFlowError(f"FFmpeg cannot read {path.name}: {said.strip()[-300:]}")
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", said)
    video = re.search(r"Stream #0.*?: Video: (\w+).*?, (\d{2,5})x(\d{2,5})(.*)", said)
    audio = re.search(r"Stream #0.*?: Audio: (\w+)", said)
    fps = re.search(r"([\d.]+) fps", video[4]) if video else None
    still = path.suffix.lower() in PICTURES and path.suffix.lower() != ".gif"
    return Info(
        seconds=int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3])
        if length and not still
        else None,
        width=int(video[2]) if video else None,
        height=int(video[3]) if video else None,
        fps=float(fps[1]) if fps and not still else None,
        video=video[1] if video else None,
        audio=audio[1] if audio else None,
    )


def sheet(
    ffmpeg: Path,
    path: Path,
    info: Info,
    *,
    start: float = 0.0,
    end: float | None = None,
    count: int = 9,
    chosen: list[float] | None = None,
    stopped: Callable[[], bool] = never,
) -> tuple[bytes, list[float]]:
    """One JPEG with frames spread over the time, or at the ``chosen`` moments, in reading
    order, and their moments."""
    assert info.seconds is not None and info.width and info.height
    end = min(end or info.seconds, info.seconds)
    if not 0 <= start < end:
        raise DevFlowError(f"the video lasts {info.seconds:.2f} s; choose a part inside it")
    count = min(max(len(chosen) if chosen else count, 1), MAX_FRAMES)
    step = (end - start) / count
    moments = chosen or [round(start + step * (i + 0.5), 2) for i in range(count)]
    wide = info.width >= info.height
    columns = {1: 1, 2: 2, 4: 2}.get(count, 3 if wide else 6 if count > 10 else 5)
    columns = min(columns if count <= 12 else (5 if wide else 8), count)
    rows = -(-count // columns)
    width = max(min(1500 // columns, 960), 160) // 2 * 2
    with tempfile.TemporaryDirectory(prefix="devflow-look-") as tmp:
        for number, moment in enumerate(moments):
            at = moment
            if info.fps:  # the frame that is seen then: FFmpeg would take the one after it
                frame = min(int(moment * info.fps + 0.01), round(info.seconds * info.fps) - 1)
                at = max((frame - 0.25) / info.fps, 0)
            code, said = call(
                ffmpeg, "-loglevel", "error", "-ss", f"{at:.4f}", "-i", str(path), "-frames:v", "1",
                "-vf", f"scale={width}:-2", f"{tmp}/{number:03}.png", stopped=stopped,
            )  # fmt: skip
            if code or not Path(tmp, f"{number:03}.png").is_file():
                raise DevFlowError(f"no frame at {moment} s: {said.strip()[-300:]}")
        out = Path(tmp) / "sheet.jpg"
        code, said = call(
            ffmpeg, "-loglevel", "error", "-i", f"{tmp}/%03d.png", "-frames:v", "1",
            "-vf", f"tile={columns}x{rows}:padding=4", "-q:v", "4", str(out), stopped=stopped,
        )  # fmt: skip
        if code:
            raise DevFlowError(f"the frames could not be put together: {said.strip()[-300:]}")
        return out.read_bytes(), moments


def measure(
    ffmpeg: Path, path: Path, info: Info, *, stopped: Callable[[], bool] = never
) -> list[str]:
    """What can be said about it without eyes or ears."""
    args = ["-i", str(path)]
    if info.video and info.seconds is not None:
        args += ["-vf", "blackdetect=d=0.3,freezedetect=n=0.001:d=1.5,scdet=t=12"]
    if info.audio:
        args += ["-af", "ebur128=peak=true,silencedetect=n=-50dB:d=0.7"]
    _, said = call(ffmpeg, *args, "-f", "null", "-", stopped=stopped)
    out: list[str] = []
    if info.video and info.seconds is not None:
        cuts = [float(t) for t in re.findall(r"lavfi\.scd\.time: ([\d.]+)", said)]
        if cuts:
            shown = ", ".join(f"{c:.1f}" for c in cuts[:40])
            out.append(
                f"{len(cuts)} hard cuts at {shown} s; a shot lasts "
                f"{info.seconds / (len(cuts) + 1):.1f} s on average"
            )
        else:
            out.append("no hard cuts")
        black = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", said)
        out += [f"black from {float(a):.1f} to {float(b):.1f} s" for a, b in black[:10]]
        frozen = re.findall(r"freeze_start: ([\d.]+)", said)
        thawed = re.findall(r"freeze_end: ([\d.]+)", said)
        for number, moment in enumerate(frozen[:10]):
            until = f"{float(thawed[number]):.1f} s" if number < len(thawed) else "the end"
            out.append(f"nothing moves from {float(moment):.1f} s to {until}")
    if info.audio:
        summary = said.rpartition("Summary:")[2]
        loud = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
        peak = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
        if loud:
            out.append(
                f"loudness {loud[1]} LUFS, peak {peak[1] if peak else '?'} dBFS "
                "(online video: about -14 LUFS, peak below -1)"
            )
        quiet = re.findall(r"silence_start: (-?[\d.]+)", said)
        out += [f"silence from {max(float(q), 0):.1f} s" for q in quiet[:10]]
    elif info.seconds is not None:
        out.append("no sound")
    return out


def waveform(ffmpeg: Path, path: Path, info: Info, *, stopped: Callable[[], bool] = never) -> bytes:
    """Loudness over time above, pitch over time below: all there is to see of a sound."""
    with tempfile.TemporaryDirectory(prefix="devflow-look-") as tmp:
        out = Path(tmp) / "sound.png"
        graph = (
            "[0:a]asplit[a][b];[a]aformat=channel_layouts=mono,showwavespic=s=1000x160[w];"
            "[b]aformat=channel_layouts=mono,showspectrumpic=s=1000x240:legend=0:scale=log[s];"
            "[w]format=rgb24[w2];[s]format=rgb24[s2];[w2][s2]vstack"
        )
        code, said = call(
            ffmpeg, "-loglevel", "error", "-i", str(path), "-filter_complex", graph,
            "-frames:v", "1", str(out), stopped=stopped,
        )  # fmt: skip
        if code:
            raise DevFlowError(f"the sound could not be drawn: {said.strip()[-300:]}")
        return out.read_bytes()


def smaller(ffmpeg: Path, path: Path, side: int, *, stopped: Callable[[], bool] = never) -> bytes:
    """A picture no longer than ``side`` pixels, as JPEG."""
    with tempfile.TemporaryDirectory(prefix="devflow-look-") as tmp:
        out = Path(tmp) / "small.jpg"
        fit = f"scale='min({side},iw)':'min({side},ih)':force_original_aspect_ratio=decrease"
        code, said = call(
            ffmpeg, "-loglevel", "error", "-i", str(path), "-frames:v", "1", "-vf", fit,
            "-q:v", "3", str(out), stopped=stopped,
        )  # fmt: skip
        if code:
            raise DevFlowError(f"FFmpeg cannot read {path.name}: {said.strip()[-300:]}")
        return out.read_bytes()
