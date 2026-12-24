"""Watching a video the way a viewer does: what is seen and what is heard, on one time line.

The frames come from the moments where something happens, not from an even grid. Movement
and cuts are measured on every frame, the sound by devflow.media.hear.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

from devflow.core.processes import never, run
from devflow.errors import DevFlowError
from devflow.media import hear
from devflow.media.look import Info, call

MAX_SECONDS = 600.0
CUT = 10.0  # FFmpeg's own threshold for a scene change
STILL = 0.12  # mean change of a pixel, 0 to 100: below it nothing moves
ON_BEAT = 0.07  # seconds; closer than this feels exact


@dataclass(frozen=True)
class Seen:
    """What happens in the picture: (moment, change since the frame before), and the cuts."""

    changes: list[tuple[float, float]]
    cuts: list[float]

    def between(self, start: float, end: float) -> list[float]:
        return [c for t, c in self.changes if start <= t < end and t not in self.cuts]

    def movement(self, start: float, end: float) -> float:
        found = self.between(start, end)
        return sum(found) / len(found) if found else 0.0


@dataclass
class Watched:
    info: Info
    start: float
    end: float
    seen: Seen | None = None
    curves: hear.Curves | None = None
    hits: list[hear.Hit] = field(default_factory=list)
    beat: hear.Beat | None = None
    heard: list[hear.Heard] = field(default_factory=list)
    said: list[hear.Said] = field(default_factory=list)
    language: str = ""
    loop: float | None = None  # how alike the last and the first frame are, 0 to 1
    notes: list[str] = field(default_factory=list)


def see(
    ffmpeg: Path, path: Path, start: float, end: float, *, stopped: Callable[[], bool] = never
) -> Seen:
    done = run(
        [
            *(str(ffmpeg), "-hide_banner", "-loglevel", "error", "-ss", f"{start}"),
            *("-t", f"{end - start}", "-i", str(path), "-an"),
            *("-vf", f"scale=320:-2,scdet=t={CUT:g},metadata=print:file=-", "-f", "null", "-"),
        ],
        timeout=900,
        stopped=stopped,
    )
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip()[-300:]
        raise DevFlowError(f"the pictures could not be read: {said}")
    changes: list[tuple[float, float]] = []
    cuts: list[float] = []
    moment = start
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        if at := re.search(r"pts_time:([\d.]+)", line):
            moment = round(start + float(at[1]), 3)
        elif line.startswith("lavfi.scd.mafd="):
            changes.append((moment, float(line.partition("=")[2])))
        elif line.startswith("lavfi.scd.time="):
            cuts.append(moment)
    return Seen(changes, cuts)


def moments(w: Watched, count: int) -> list[float]:
    """Where to look: the opening, every shot, the strongest movement, the end."""
    span = w.end - w.start
    last = max(w.start, w.end - 0.1)
    if w.seen is None:
        return [round(w.start + span * (i + 0.5) / count, 2) for i in range(count)]
    wanted = [w.start + min(0.1, span / 4)]
    if span > 3:
        wanted += [w.start + 0.7, w.start + 1.6]
    edges = [w.start, *w.seen.cuts, w.end]
    shots = sorted((b - a, a, b) for a, b in pairwise(edges) if b - a > 0.1)
    wanted += [a + min(length * 0.6, 1.5) for length, a, _ in reversed(shots)]
    wanted.append(last)
    strongest = sorted(
        (c for c in w.seen.changes if c[0] not in w.seen.cuts), key=lambda c: c[1], reverse=True
    )
    wanted += [t for t, change in strongest[:3] if change > 1]
    wanted += [w.start + span * (i + 0.5) / count for i in range(count)]
    apart = min(0.25, span / (count * 2))
    chosen: list[float] = []
    for moment in wanted:
        moment = round(min(max(moment, w.start), last), 2)
        if len(chosen) < count and all(abs(moment - c) >= apart for c in chosen):
            chosen.append(moment)
    return sorted(chosen)


def alike(
    ffmpeg: Path, path: Path, start: float, end: float, *, stopped: Callable[[], bool] = never
) -> float | None:
    """How alike the first and the last frame are: near 1, the video loops without a jump."""
    with tempfile.TemporaryDirectory(prefix="devflow-watch-") as tmp:
        for name, moment in (("a", start), ("b", max(start, end - 0.05))):
            code, _ = call(
                ffmpeg, "-loglevel", "error", "-ss", f"{moment}", "-i", str(path),
                "-frames:v", "1", "-vf", "scale=320:-2", f"{tmp}/{name}.png", stopped=stopped,
            )  # fmt: skip
            if code or not Path(tmp, f"{name}.png").is_file():
                return None
        _, said = call(
            ffmpeg, "-i", f"{tmp}/a.png", "-i", f"{tmp}/b.png", "-lavfi", "ssim", "-f", "null", "-",
            stopped=stopped,
        )  # fmt: skip
    found = re.search(r"All:([\d.]+)", said)
    return round(float(found[1]), 2) if found else None


# --- in words -----------------------------------------------------------------------------


def story(w: Watched) -> list[str]:
    """What happens when, line by line, for a model that sees the frames and reads the rest."""
    out: list[str] = []
    span = w.end - w.start
    if w.seen is not None:
        parts = min(40, max(8, int(span * 4)))
        step = span / parts
        moves = [
            w.seen.movement(w.start + i * step, w.start + (i + 1) * step) for i in range(parts)
        ]
        out.append(f"movement {hear.blocks(moves, 0, max(4.0, max(moves)))}")
        if w.curves is not None:
            out.append(f"loudness {hear.shape(w.curves, parts)}")
        out.append(f"(each mark is {step:.2g} s, from {w.start:g} to {w.end:g} s)")
    elif w.curves is not None:
        out.append(f"loudness {hear.shape(w.curves)} from {w.start:g} to {w.end:g} s")
    if w.beat is not None:
        steady = "steady" if w.beat.sure > 0.45 else "loose"
        out.append(f"beat: {w.beat.bpm:g} bpm, {steady}, the first at {w.beat.first:g} s")
    for heard in w.heard:
        named = ", ".join(f"{name} {sure:.0%}" for name, sure in heard.names) or "nothing it knows"
        out.append(f"heard {heard.start:.1f}-{heard.end:.1f} s: {named}")
    if w.hits:
        names = {"low": "low", "mid": "mid", "high": "high"}
        listed = ", ".join(f"{h.at:.2f} {names[h.kind]}" for h in w.hits)
        out.append(f"sounds start at (s, pitch): {listed}")
    if w.said:
        out.append(f"said{f' ({w.language})' if w.language else ''}:")
        out += [f"  {s.start:.1f}-{s.end:.1f} s: {s.text}" for s in w.said]
    return out + findings(w)


def findings(w: Watched) -> list[str]:
    """What a viewer would feel and nobody sees in single frames."""
    out: list[str] = []
    seen, span = w.seen, w.end - w.start
    opening = w.start < 0.05
    if seen is not None and seen.cuts:
        shown = ", ".join(f"{c:.2f}" for c in seen.cuts[:40])
        out.append(
            f"{len(seen.cuts)} cuts at {shown} s, a shot lasts {span / (len(seen.cuts) + 1):.1f} s"
        )
    elif seen is not None and span > 2:
        out.append("no hard cuts")
    if seen is not None and opening and span > 3:
        moving = next((t for t, c in seen.changes if t > 0 and c > 0.8), None)
        sound = None
        if w.curves is not None:
            sound = next((w.curves.at(i) for i, v in enumerate(w.curves.all) if v > -35), None)
        events = [c for c in seen.cuts if c <= 3]
        out.append(
            "opening: the picture moves "
            + (f"from {moving:.1f} s" if moving is not None else "at no point")
            + (f", the first clear sound at {sound:.1f} s" if sound is not None else ", no sound")
            + f", {len(events)} cuts in the first 3 s"
        )
        if moving is None or moving > 0.5:
            out.append("WEAK: nothing moves at the start; most viewers decide in the first second")
    if seen is not None:
        for begin, until in _still(seen, w):
            out.append(f"WEAK: nothing moves from {begin:.1f} to {until:.1f} s")
        if span > 6 and len(seen.cuts) >= 2:
            edges = [w.start, *seen.cuts, w.end]
            longest = max(pairwise(edges), key=lambda e: e[1] - e[0])
            if longest[1] - longest[0] > max(4.0, 2.5 * span / len(edges)):
                out.append(f"the longest shot runs from {longest[0]:.1f} to {longest[1]:.1f} s")
    if seen is not None and seen.cuts and w.beat is not None and w.beat.sure > 0.3:
        off = [(c, w.beat.nearest(c)) for c in seen.cuts]
        late = [f"{c:.2f} ({d:+.2f})" for c, d in off if abs(d) > ON_BEAT]
        out.append(
            f"{len(off) - len(late)} of {len(off)} cuts fall on a beat"
            + (f"; off, in seconds: {', '.join(late[:12])}" if late else "")
        )
    if seen is not None and seen.cuts and w.curves is not None:
        bare = [c for c in seen.cuts if not any(abs(h.at - c) <= 0.12 for h in w.hits)]
        if bare and len(bare) > len(seen.cuts) / 2:
            out.append(f"no sound marks the cuts at {', '.join(f'{c:.2f}' for c in bare[:12])} s")
    if w.loop is not None and opening:
        fits = "loops without a jump" if w.loop > 0.85 else "jumps when it starts again"
        out.append(f"the last frame is {w.loop:.0%} like the first: {fits}")
    return out


def _still(seen: Seen, w: Watched) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    begin: float | None = None
    for moment, change in [*seen.changes, (w.end, 99.0)]:
        if change < STILL:
            begin = moment if begin is None else begin
        elif begin is not None:
            if moment - begin >= 1.0:
                out.append((begin, moment))
            begin = None
    return out[:8]
