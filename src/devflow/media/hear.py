"""Hearing: what a sound holds, found on this computer and written down.

Claude receives pictures and text, no sound. So DevFlow listens for it: loudness and hits
from the samples themselves, the tempo and the beats from the hits, the names of sounds
(music, explosion, laughter, roar ...) from a sound recognition model, and the words from a
speech recognition model. Nothing leaves the computer.
"""

from __future__ import annotations

import json
import math
import operator
import tempfile
from array import array
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from devflow.core.processes import never, run
from devflow.errors import DevFlowError

RATE = 16_000
STEP = 0.02  # seconds one value of a curve stands for
_FRAME = int(RATE * STEP)
_FLOOR = -70.0
SPEECH_PIECE = 28.0  # the speech model listens to at most 30 seconds at once
MAX_SPEECH = 300.0
MAX_WINDOWS = 30
SURE = 0.3  # a sound is named from this probability on
_VOICES = {"Speech", "Singing", "Conversation", "Narration, monologue", "Rapping"}
_VOICES |= {"Male speech, man speaking", "Female speech, woman speaking"}
_VOICES |= {"Child speech, kid speaking"}


@dataclass(frozen=True)
class Curves:
    """Loudness in dB every ``STEP`` seconds: all of it, the lows and the highs."""

    start: float
    all: list[float]
    low: list[float]
    high: list[float]

    @property
    def seconds(self) -> float:
        return len(self.all) * STEP

    def at(self, index: int) -> float:
        return round(self.start + index * STEP, 2)


@dataclass(frozen=True)
class Hit:
    at: float
    force: float  # dB it rises above what was there
    kind: str  # "low", "mid", "high"


@dataclass(frozen=True)
class Beat:
    bpm: float
    first: float
    sure: float  # 0 to 1

    def nearest(self, moment: float) -> float:
        """How far a moment is from the closest beat, in seconds: negative is early."""
        gap = 60 / self.bpm
        return (moment - self.first + gap / 2) % gap - gap / 2


@dataclass(frozen=True)
class Heard:
    start: float
    end: float
    names: list[tuple[str, float]]


@dataclass(frozen=True)
class Said:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Listener:
    """The programs that name sounds and write down speech."""

    tagger: Path
    model: Path
    labels: Path
    writer: Path
    speech: tuple[Path, Path, Path] = field(default=(Path(), Path(), Path()))


# --- from the samples ---------------------------------------------------------------------


def curves(
    ffmpeg: Path,
    path: Path,
    start: float,
    end: float,
    *,
    stopped: Callable[[], bool] = never,
) -> Curves:
    graph = (
        f"[0:a:0]aresample={RATE},aformat=channel_layouts=mono,asplit=3[a][b][c];"
        "[b]lowpass=f=150,lowpass=f=150[l];[c]highpass=f=4000[h];[a][l][h]amerge=inputs=3[o]"
    )
    command = [
        *(str(ffmpeg), "-hide_banner", "-loglevel", "error", "-ss", f"{start}"),
        *("-t", f"{end - start}", "-i", str(path), "-filter_complex", graph, "-map", "[o]"),
        *("-f", "s16le", "-"),
    ]
    done = run(command, timeout=600, stopped=stopped)
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip()[-300:]
        raise DevFlowError(f"the sound could not be read: {said}")
    samples = array("h", done.stdout[: len(done.stdout) // 6 * 6])
    bands = [_levels(samples[i::3]) for i in range(3)]
    return Curves(start, *bands)


def _levels(samples: array[int]) -> list[float]:
    out = []
    for at in range(0, len(samples) - _FRAME + 1, _FRAME):
        frame = samples[at : at + _FRAME]
        power = sum(map(operator.mul, frame, frame)) / _FRAME
        out.append(max(10 * math.log10(power / 32768**2), _FLOOR) if power else _FLOOR)
    return out


def _rises(levels: list[float]) -> list[float]:
    """How much louder each moment is than the 100 ms before it."""
    return [
        max(0.0, level - max(levels[max(0, i - 5) : i] or [_FLOOR]))
        for i, level in enumerate(levels)
    ]


def hits(c: Curves, most: int = 24) -> list[Hit]:
    """The strongest starts of sounds, in order of time."""
    everything = {"mid": _rises(c.all), "low": _rises(c.low), "high": _rises(c.high)}
    found: list[Hit] = []
    for i, level in enumerate(c.all):
        if level < -45:
            continue
        forces = {kind: rises[i] for kind, rises in everything.items()}
        if c.low[i] < level - 20:
            forces["low"] = 0.0
        if c.high[i] < level - 25:
            forces["high"] = 0.0
        kind = max(forces, key=lambda k: forces[k])
        around = range(max(0, i - 3), min(len(c.all), i + 4))
        if forces[kind] < 6 or any(
            max(r[j] for r in everything.values()) > forces[kind] for j in around
        ):
            continue
        if found and c.at(i) - found[-1].at < 0.08:
            continue
        found.append(Hit(c.at(i), round(forces[kind], 1), kind))
    strongest = sorted(found, key=lambda h: h.force, reverse=True)[:most]
    return sorted(strongest, key=lambda h: h.at)


def beat(c: Curves) -> Beat | None:
    """The tempo, if the sound has a steady one."""
    if c.seconds < 4:
        return None
    pulse = [
        min(a, 20) + 1.5 * min(low, 20) + 0.5 * min(h, 20)
        for a, low, h in zip(_rises(c.all), _rises(c.low), _rises(c.high), strict=True)
    ]
    mean = sum(pulse) / len(pulse)
    pulse = [p - mean for p in pulse]
    power = sum(p * p for p in pulse)
    if power <= 0:
        return None

    def alike(lag: int) -> float:
        return sum(map(operator.mul, pulse, pulse[lag:])) / power

    # Half a beat to two seconds; a tempo repeats at its multiples too.
    lags = {lag: alike(lag) for lag in range(int(0.28 / STEP), int(2.1 / STEP))}
    best, score = 0, 0.0
    for lag in range(int(0.3 / STEP), int(1.0 / STEP) + 1):
        twice = max(lags[n] for n in range(2 * lag - 1, 2 * lag + 2) if n in lags)
        bpm = 60 / (lag * STEP)
        liked = math.exp(-0.5 * (math.log2(bpm / 120) / 0.9) ** 2)
        value = (lags[lag] + 0.6 * twice) * liked
        if value > score:
            best, score = lag, value
    if not best or lags[best] < 0.12:
        return None
    # Finer than one step: the lag that fits over many beats.
    fine, gap = -1e9, best * STEP
    for tenth in range(-10, 11):
        exact = best + tenth / 10
        total: float = 0.0
        times = min(8, int(len(pulse) / exact) - 1)
        for n in range(1, times + 1):
            at = exact * n
            i, part = int(at), at % 1
            total += alike(i) * (1 - part) + alike(i + 1) * part
        if times and total / times > fine:
            fine, gap = total / times, exact * STEP
    steps = gap / STEP

    def on(offset: float) -> float:
        count = int((len(pulse) - 1 - offset) / steps) + 1
        return sum(pulse[round(offset + n * steps)] for n in range(count)) / max(count, 1)

    first = max((o / 2 for o in range(int(steps * 2))), key=on)
    return Beat(round(60 / gap, 1), round(c.start + first * STEP, 2), round(min(lags[best], 1), 2))


def shape(c: Curves, count: int = 40) -> str:
    """The loudness over the time as one line of blocks."""
    return blocks([max(p) for p in _parts(c.all, count)], -50, -8)


def blocks(values: list[float], low: float, high: float) -> str:
    marks = " ▁▂▃▄▅▆▇█"
    top = len(marks) - 1
    return "".join(
        marks[round(min(max((v - low) / (high - low), 0), 1) * top)] if high > low else marks[0]
        for v in values
    )


def _parts(values: list[float], count: int) -> list[list[float]]:
    count = max(1, min(count, len(values)))
    size = len(values) / count
    return [
        values[int(i * size) : max(int((i + 1) * size), int(i * size) + 1)] for i in range(count)
    ]


# --- with the models ----------------------------------------------------------------------


def _piece(
    ffmpeg: Path, path: Path, start: float, seconds: float, out: Path, stopped: Callable[[], bool]
) -> None:
    done = run(
        [
            *(str(ffmpeg), "-hide_banner", "-loglevel", "error", "-ss", f"{start}"),
            *("-t", f"{seconds}", "-i", str(path), "-vn", "-ac", "1", "-ar", f"{RATE}"),
            *("-c:a", "pcm_s16le", str(out)),
        ],
        timeout=120,
        stopped=stopped,
    )
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip()[-300:]
        raise DevFlowError(f"the sound could not be read: {said}")


def _answers(command: list[str], stopped: Callable[[], bool], limit: float) -> str:
    done = run(command, timeout=limit, stopped=stopped)
    said = (done.stdout + b"\n" + done.stderr).decode("utf-8", "replace")
    if done.returncode:
        raise DevFlowError(f"{Path(command[0]).stem} did not work: {said.strip()[-300:]}")
    return said


def names(
    ffmpeg: Path,
    listener: Listener,
    path: Path,
    start: float,
    end: float,
    *,
    stopped: Callable[[], bool] = never,
) -> list[Heard]:
    """What there is to hear, window by window; equal neighbours are joined."""
    length = max(2.0, (end - start) / MAX_WINDOWS)
    count = max(1, round((end - start) / length))
    length = (end - start) / count
    with tempfile.TemporaryDirectory(prefix="devflow-hear-") as tmp:

        def window(number: int) -> Heard:
            at = start + number * length
            # A little of the neighbours: a sound is known by its beginning and its end.
            left, right = max(start, at - 0.3), min(end, at + length + 0.3)
            wav = Path(tmp) / f"{number}.wav"
            _piece(ffmpeg, path, left, right - left, wav, stopped)
            said = _answers(
                [
                    str(listener.tagger),
                    f"--zipformer-model={listener.model}",
                    f"--labels={listener.labels}",
                    "--top-k=6",
                    str(wav),
                ],
                stopped,
                60,
            )
            return Heard(round(at, 2), round(at + length, 2), tags(said))

        with ThreadPoolExecutor(max_workers=3) as pool:
            found = list(pool.map(window, range(count)))
    out: list[Heard] = []
    for heard in found:
        if out and [n for n, _ in out[-1].names] == [n for n, _ in heard.names]:
            out[-1] = Heard(out[-1].start, heard.end, out[-1].names)
        else:
            out.append(heard)
    return out


def tags(said: str) -> list[tuple[str, float]]:
    out = []
    for line in said.splitlines():
        if not line.startswith("AudioEvent("):
            continue
        name = line.split('name="', 1)[-1].split('"', 1)[0]
        try:
            sure = float(line.rsplit("prob=", 1)[-1].rstrip(") \r"))
        except ValueError:
            continue
        if sure >= SURE:
            out.append((name, round(sure, 2)))
    return out[:4]


def has_voice(heard: list[Heard]) -> bool:
    return any(name in _VOICES for h in heard for name, _ in h.names)


def speech(
    ffmpeg: Path,
    listener: Listener,
    path: Path,
    start: float,
    end: float,
    *,
    stopped: Callable[[], bool] = never,
) -> tuple[list[Said], str]:
    """The words with their times, and the language."""
    encoder, decoder, tokens = listener.speech
    out: list[Said] = []
    languages: list[str] = []
    end = min(end, start + MAX_SPEECH)
    with tempfile.TemporaryDirectory(prefix="devflow-hear-") as tmp:
        at = start
        while at < end - 0.2:
            length = min(SPEECH_PIECE, end - at)
            wav = Path(tmp) / "piece.wav"
            _piece(ffmpeg, path, at, length, wav, stopped)
            said = _answers(
                [
                    str(listener.writer),
                    f"--whisper-encoder={encoder}",
                    f"--whisper-decoder={decoder}",
                    f"--tokens={tokens}",
                    "--num-threads=4",
                    "--whisper-enable-segment-timestamps=true",
                    str(wav),
                ],
                stopped,
                300,
            )
            found, language = words(said, at, length)
            out += found
            languages += [language] if language and found else []
            at += length
    return out, max(set(languages), key=languages.count) if languages else ""


def words(said: str, at: float, length: float) -> tuple[list[Said], str]:
    line = next((x for x in said.splitlines() if x.startswith("{")), "")
    try:
        data = json.loads(line)
    except ValueError:
        return [], ""
    whole = " ".join(str(data.get("text") or "").split())
    starts = data.get("segment_timestamps") or []
    lasts = data.get("segment_durations") or []
    texts = data.get("segment_texts") or []
    out = [
        Said(round(at + s, 1), round(at + min(s + d, length), 1), " ".join(str(t).split()))
        for s, d, t in zip(starts, lasts, texts, strict=False)
        if str(t).strip()
    ]
    if not out and whole:
        out = [Said(round(at, 1), round(at + length, 1), whole)]
    # What the model writes when nobody speaks.
    out = [s for s in out if any(ch.isalpha() for ch in s.text) and s.text[0] not in "[(♪*"]
    return out, str(data.get("lang") or "")
