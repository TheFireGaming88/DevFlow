"""Clips, layers and sounds put together into one video.

The list the model gives becomes one FFmpeg filter graph, so nothing is encoded twice.
Filter names: https://ffmpeg.org/ffmpeg-filters.html.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from devflow.core.processes import never
from devflow.errors import DevFlowError
from devflow.media.files import PICTURES, SOUNDS, VIDEOS, Places
from devflow.media.look import Info, call, probe
from devflow.media.render import AAC, H264, MAX_SECONDS, MAX_SIDE

MAX_CLIPS = 60
EDIT_SECONDS = 3600.0
FITS = ("cover", "contain", "blur")
JOINS = (
    "fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown",
    "slideleft", "slideright", "slideup", "slidedown", "smoothleft", "smoothright", "circleopen",
    "circleclose", "radial", "pixelize", "hblur", "zoomin",
)  # fmt: skip
# Filters that only change colours and sharpness: none of them opens a file.
LOOKS = ("eq", "colorbalance", "colortemperature", "hue", "vignette", "unsharp", "curves", "gblur")
_LOOK = re.compile(r"(\w+)(=[\w=:./+\- ]*)?")


def number(data: dict[str, Any], key: str, default: float, low: float, high: float) -> float:
    value = data.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise DevFlowError(f"{key} must be a number between {low:g} and {high:g}")
    return float(value)


def _list(spec: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = spec.get(key) or []
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise DevFlowError(f"{key} must be a list of objects")
    return value


def _look(text: object) -> str:
    """Colour filters as FFmpeg writes them, such as ``eq=contrast=1.1:saturation=1.2``."""
    if text is None or text == "":
        return ""
    parts = str(text).split(",")
    for part in parts:
        match = _LOOK.fullmatch(part.strip())
        if match is None or match[1] not in LOOKS or "file" in part:
            raise DevFlowError(f"look may only use these filters: {', '.join(LOOKS)}")
    return "," + ",".join(p.strip() for p in parts)


class Graph:
    """The inputs and filters of one command."""

    def __init__(self, ffmpeg: Path, width: int, height: int, fps: int) -> None:
        self.ffmpeg, self.width, self.height, self.fps = ffmpeg, width, height, fps
        self.inputs: list[str] = []
        self.count = 0
        self.steps: list[str] = []
        self.sounds: list[str] = []

    def add(self, path: Path, *options: str) -> int:
        if path.suffix.lower() == ".webm":
            options = (*options, "-c:v", "libvpx-vp9")  # the usual decoder drops transparency
        self.inputs += [*options, "-i", str(path)]
        self.count += 1
        return self.count - 1

    def sound(self, source: str, chain: str, at: float) -> None:
        name = f"s{len(self.sounds)}"
        wait = f",adelay={round(at * 1000)}:all=1" if at > 0 else ""
        self.steps.append(
            f"[{source}]{chain},aresample=48000,aformat=channel_layouts=stereo{wait}[{name}]"
        )
        self.sounds.append(name)

    def fit(self, how: str) -> str:
        size = f"{self.width}:{self.height}"
        if how == "contain":
            return (
                f"scale={size}:force_original_aspect_ratio=decrease,pad={size}:(ow-iw)/2:(oh-ih)/2"
            )
        if how == "blur":
            return (
                f"split[a][b];[a]scale={size}:force_original_aspect_ratio=increase,crop={size},"
                f"gblur=sigma=40,eq=brightness=-0.08[c];"
                f"[b]scale={size}:force_original_aspect_ratio=decrease[d];"
                f"[c][d]overlay=(W-w)/2:(H-h)/2"
            )
        return f"scale={size}:force_original_aspect_ratio=increase,crop={size}"


def edit(
    places: Places,
    spec: dict[str, Any],
    out: Path,
    ffmpeg: Path,
    *,
    stopped: Callable[[], bool] = never,
) -> tuple[float, list[str]]:
    """Write the video; returns how long it is and what the user should know."""
    width = int(number(spec, "width", 1920, 16, MAX_SIDE)) // 2 * 2
    height = int(number(spec, "height", 1080, 16, MAX_SIDE)) // 2 * 2
    fps = int(number(spec, "fps", 30, 1, 60))
    clips = _list(spec, "clips")
    if not 1 <= len(clips) <= MAX_CLIPS:
        raise DevFlowError(f"give between 1 and {MAX_CLIPS} clips")
    graph = Graph(ffmpeg, width, height, fps)
    total = 0.0
    current = ""
    for index, clip in enumerate(clips):
        path = places.source(clip.get("file"))
        info = probe(ffmpeg, path)
        length = _clip(graph, index, clip, path, info)
        join = clip.get("join") if index else None
        overlap = 0.0
        if isinstance(join, dict):
            kind = join.get("type", "fade")
            if kind not in JOINS:
                raise DevFlowError(f"join.type must be one of {', '.join(JOINS)}")
            overlap = number(join, "seconds", 0.4, 0.04, 5)
            if overlap >= min(total, length):
                raise DevFlowError(f"the join of clip {index + 1} is longer than a clip beside it")
            graph.steps.append(
                f"[{current}][v{index}]xfade=transition={kind}:duration={overlap}:"
                f"offset={total - overlap:.3f},settb=AVTB[j{index}]"
            )
        elif index:
            graph.steps.append(f"[{current}][v{index}]concat=n=2:v=1:a=0,settb=AVTB[j{index}]")
        current = f"j{index}" if index else "v0"
        begin = total - overlap
        if info.audio and number(clip, "volume", 1, 0, 4) > 0:
            _clip_sound(graph, clip, length, begin, overlap)
        total = begin + length
    if total > MAX_SECONDS:
        raise DevFlowError(f"the video would last {total:.0f} s; at most {MAX_SECONDS:.0f}")
    for index, layer in enumerate(_list(spec, "layers")):
        current = _layer(graph, places, layer, index, current, total)
    for sound in _list(spec, "sounds"):
        _sound(graph, places, sound, total)
    graph.steps.append(
        f"[{current}]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[video]"
    )
    notes = []
    command = ["-loglevel", "error", "-y", *graph.inputs]
    ends = ["-map", "[video]"]
    if graph.sounds:
        loud = number(spec, "loudness", -14, -40, -5)
        mixed = "".join(f"[{s}]" for s in graph.sounds)
        graph.steps.append(
            f"{mixed}amix=inputs={len(graph.sounds)}:normalize=0:duration=longest,apad,"
            f"atrim=0:{total:.3f},loudnorm=I={loud}:TP=-1.5:LRA=11,aresample=48000[audio]"
        )
        ends += ["-map", "[audio]", *AAC]
    else:
        notes.append("none of the clips and sounds has audio: the video is silent")
    command += ["-filter_complex", ";".join(graph.steps), *ends, *H264, "-r", str(fps)]
    try:
        code, said = call(
            ffmpeg, *command, "-t", f"{total:.3f}", str(out), stopped=stopped, limit=EDIT_SECONDS
        )
    except subprocess.TimeoutExpired:
        raise DevFlowError("the video took more than an hour; make it shorter") from None
    if code:
        raise DevFlowError(f"FFmpeg could not make the video: {said.strip()[-1500:]}")
    return total, notes


def _clip(graph: Graph, index: int, clip: dict[str, Any], path: Path, info: Info) -> float:
    kind = path.suffix.lower()
    if kind not in (*VIDEOS, *PICTURES) or not info.width:
        raise DevFlowError(f"{path.name} is neither a video nor a picture")
    how = clip.get("fit", "cover")
    if how not in FITS:
        raise DevFlowError(f"fit must be one of {', '.join(FITS)}")
    speed = number(clip, "speed", 1, 0.1, 10)
    if info.seconds is None:
        length = number(clip, "seconds", 3, 0.1, 120)
        source = graph.add(path, "-loop", "1", "-framerate", str(graph.fps), "-t", f"{length}")
        cut = "setpts=PTS-STARTPTS"
    else:
        start = number(clip, "start", 0, 0, info.seconds)
        end = number(clip, "end", info.seconds, 0, info.seconds + 0.05)
        length = (min(end, info.seconds) - start) / speed
        if length < 0.04:
            raise DevFlowError(f"nothing is left of {path.name} between {start} and {end} s")
        source = graph.add(path)
        cut = f"trim={start}:{end},setpts=(PTS-STARTPTS)/{speed}"
    graph.steps.append(
        f"[{source}:v]{cut},{graph.fit(how)}{_look(clip.get('look'))},fps={graph.fps},"
        # Held on its last frame, or a clip that ends early would shorten everything after it.
        f"tpad=stop_mode=clone:stop_duration=1,trim=0:{length:.3f},setpts=PTS-STARTPTS,"
        f"format=yuv420p,setsar=1,settb=AVTB[v{index}]"
    )
    return length


def _clip_sound(
    graph: Graph, clip: dict[str, Any], length: float, begin: float, overlap: float
) -> None:
    speed = number(clip, "speed", 1, 0.1, 10)
    start = number(clip, "start", 0, 0, MAX_SECONDS * 10)
    chain = f"atrim={start}:{start + length * speed:.3f},asetpts=PTS-STARTPTS"
    left = speed
    while left > 2 or left < 0.5:  # what one atempo filter can do well
        step = 2.0 if left > 2 else 0.5
        chain += f",atempo={step}"
        left /= step
    if left != 1:
        chain += f",atempo={left:.5f}"
    chain += f",volume={number(clip, 'volume', 1, 0, 4)}"
    # A hard edge in a sound clicks; a joined clip fades with its picture.
    edge = max(overlap, 0.02)
    chain += f",afade=t=in:d={edge},afade=t=out:st={max(length - edge, 0):.3f}:d={edge}"
    graph.sound(f"{graph.count - 1}:a", chain, begin)


def _layer(
    graph: Graph, places: Places, layer: dict[str, Any], index: int, under: str, total: float
) -> str:
    path = places.source(layer.get("file"))
    info = probe(graph.ffmpeg, path)
    if not info.width:
        raise DevFlowError(f"{path.name} is neither a video nor a picture")
    at = number(layer, "at", 0, 0, total)
    until = number(layer, "until", total, 0, total)
    still = info.seconds is None
    options = ("-loop", "1", "-framerate", str(graph.fps), "-t", f"{until - at}") if still else ()
    source = graph.add(path, *options)
    size = ""
    if layer.get("width") is not None:
        size = f",scale={int(number(layer, 'width', 0, 2, MAX_SIDE))}:-2"
    x, y = (int(number(layer, k, 0, -MAX_SIDE, MAX_SIDE)) for k in ("x", "y"))
    graph.steps.append(f"[{source}:v]setpts=PTS-STARTPTS+{at}/TB{size}[l{index}]")
    graph.steps.append(
        f"[{under}][l{index}]overlay={x}:{y}:enable='between(t,{at},{until})':"
        f"eof_action=pass[o{index}]"
    )
    return f"o{index}"


def _sound(graph: Graph, places: Places, sound: dict[str, Any], total: float) -> None:
    path = places.source(sound.get("file"))
    info = probe(graph.ffmpeg, path)
    if path.suffix.lower() not in (*SOUNDS, *VIDEOS) or not info.audio or info.seconds is None:
        raise DevFlowError(f"{path.name} has no sound")
    at = number(sound, "at", 0, 0, total)
    start = number(sound, "start", 0, 0, info.seconds)
    end = min(number(sound, "end", info.seconds, 0, info.seconds + 0.05), start + total - at)
    length = end - start
    if length <= 0.02:
        raise DevFlowError(f"nothing is left of {path.name} between {start} and {end} s")
    fade_in = number(sound, "fade_in", 0.01, 0, length)
    fade_out = number(sound, "fade_out", 0.02, 0, length)
    chain = (
        f"atrim={start}:{end:.3f},asetpts=PTS-STARTPTS,volume={number(sound, 'volume', 1, 0, 4)},"
        f"afade=t=in:d={fade_in},afade=t=out:st={length - fade_out:.3f}:d={fade_out}"
    )
    graph.sound(f"{graph.add(path)}:a", chain, at)
