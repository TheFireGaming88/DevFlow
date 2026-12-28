"""``devflow mcp-server media``: an MCP server that makes pictures, videos and sounds.

What it writes stays inside the project, and what it runs is DevFlow's own: no tool here
takes a command. Fetching FFmpeg always asks the user; filming a window and looking for sounds
online ask unless the user let the task work without asking.
"""

from __future__ import annotations

import base64
import re
import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from devflow.domain.enums import ActionCategory
from devflow.errors import DevFlowError
from devflow.mcp import sounds
from devflow.mcp.server import text
from devflow.media import edit as edit_mod
from devflow.media import hear, icons, look, record, tools, watch
from devflow.media.files import MADE, PAPER, PICTURES, SOUNDS, VIDEOS, WATCHED, Places
from devflow.media.render import Shot, render
from devflow.policy.inline import InlineApprovals, Notify

INSTRUCTIONS = (
    "Makes pictures, videos and sounds in the project folder. Write a scene as a page (HTML, "
    "CSS, SVG, canvas, WebGL) and media_render turns it into a picture, a video or a sound. "
    "media_edit joins clips, layers and sounds. media_look shows the result: use it on "
    "everything you make before you call it finished. media_watch is how you watch and listen "
    "to a video or a sound, the user's or your own: use it on every finished video. "
    "media_sounds finds recordings and music: use it before you make a sound yourself. Paths "
    "are relative to the project."
)

_READ = {"readOnlyHint": True, "openWorldHint": False}
_WRITE = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
_NUMBER = {"type": "number"}
_INT = {"type": "integer"}
_FILE = {"type": "string"}


def _object(properties: dict[str, Any], *required: str) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(required)}


TOOLS: list[dict[str, Any]] = [
    {
        "name": "media_render",
        "description": (
            "Draw a page of the project in a browser and write it as a picture (.png .jpg "
            ".webp), a video (.mp4 .webm .mov .gif) or a sound (.wav .mp3 .ogg .m4a), chosen "
            "by the ending of `out`; a .pdf prints it as a document. Time runs frame by frame: "
            "CSS animations, Web Animations, requestAnimationFrame, timers and "
            "<video data-at data-from> all show "
            "exactly the moment of the frame, so nothing stutters. A page may define "
            "`window.ready` (a promise to wait for) and `window.soundtrack = async (ctx, "
            "seconds) => {...}`, which builds the sound with Web Audio nodes on an "
            "OfflineAudioContext at 48 kHz. Every page has `df`, DevFlow's kit for motion, "
            "textures and sound (see the guides). The page has no network: put fonts and "
            "libraries into the project. Returns what it looks like."
        ),
        "inputSchema": _object(
            {
                "page": {**_FILE, "description": "the .html file"},
                "out": {**_FILE, "description": "the file to make, e.g. media/title.mp4"},
                "width": {**_INT, "default": 1920},
                "height": {**_INT, "default": 1080},
                "seconds": {**_NUMBER, "description": "length of a video or sound"},
                "fps": {**_INT, "default": 30},
                "at": {**_NUMBER, "description": "a picture: the moment it shows, in seconds"},
                "transparent": {
                    "type": "boolean",
                    "description": "keep what the page does not paint see-through "
                    "(.png .webp .webm .mov), to lay it over footage",
                },
            },
            "page",
            "out",
        ),
        "annotations": _WRITE,
    },
    {
        "name": "media_edit",
        "description": (
            "Join clips one after the other, lay titles over them and mix the sound, into one "
            ".mp4. The sound is brought to one loudness."
        ),
        "inputSchema": _object(
            {
                "out": _FILE,
                "width": {**_INT, "default": 1920},
                "height": {**_INT, "default": 1080},
                "fps": {**_INT, "default": 30},
                "loudness": {**_NUMBER, "description": "LUFS, -14 unless said otherwise"},
                "clips": {
                    "type": "array",
                    "items": _object(
                        {
                            "file": {**_FILE, "description": "a video or a picture"},
                            "start": _NUMBER,
                            "end": _NUMBER,
                            "seconds": {**_NUMBER, "description": "how long a picture stays"},
                            "speed": {**_NUMBER, "description": "2 is twice as fast"},
                            "volume": {**_NUMBER, "description": "of its own sound; 0 is mute"},
                            "fit": {
                                "enum": list(edit_mod.FITS),
                                "description": "cover cuts the edges off, contain adds bars, "
                                "blur fills them with the clip itself (16:9 footage in 9:16)",
                            },
                            "look": {
                                "type": "string",
                                "description": "FFmpeg colour filters, e.g. "
                                "eq=contrast=1.08:saturation=1.15",
                            },
                            "join": {
                                "type": "object",
                                "description": "how it follows the clip before; without it: a cut",
                                "properties": {
                                    "type": {"enum": list(edit_mod.JOINS)},
                                    "seconds": _NUMBER,
                                },
                            },
                        },
                        "file",
                    ),
                },
                "layers": {
                    "type": "array",
                    "description": "pictures or transparent videos over the clips",
                    "items": _object(
                        {
                            "file": _FILE,
                            "at": _NUMBER,
                            "until": _NUMBER,
                            "x": _INT,
                            "y": _INT,
                            "width": _INT,
                        },
                        "file",
                    ),
                },
                "sounds": {
                    "type": "array",
                    "items": _object(
                        {
                            "file": _FILE,
                            "at": _NUMBER,
                            "start": _NUMBER,
                            "end": _NUMBER,
                            "volume": _NUMBER,
                            "fade_in": _NUMBER,
                            "fade_out": _NUMBER,
                        },
                        "file",
                    ),
                },
            },
            "out",
            "clips",
        ),
        "annotations": _WRITE,
    },
    {
        "name": "media_look",
        "description": (
            "See a video as a sheet of frames, a picture at full and at thumbnail size, a sound "
            "as a waveform with its pitches below. Also measures size, length, cuts, black and "
            "frozen parts, loudness and silence."
        ),
        "inputSchema": _object(
            {
                "file": _FILE,
                "start": _NUMBER,
                "end": _NUMBER,
                "frames": {**_INT, "description": "how many, 1 to 30; 9 unless said otherwise"},
            },
            "file",
        ),
        "annotations": _READ,
    },
    {
        "name": "media_watch",
        "description": (
            "Watch and listen to a video or a sound, your own or the user's (also attached "
            "ones, by their full path). You get frames from the moments where something "
            "happens and, on one time line: movement, cuts, loudness, the beat and its tempo, "
            "the names of what is heard (music, explosion, laughter ...), when sounds start, "
            "the words that are spoken, and what a viewer would feel: a weak opening, dead "
            "stretches, cuts beside the beat, a loop that jumps. For how one movement looks, "
            "watch 0.5 to 1 s with `start` and `end`."
        ),
        "inputSchema": _object(
            {
                "file": _FILE,
                "start": _NUMBER,
                "end": _NUMBER,
                "frames": {**_INT, "description": "how many, 1 to 30; 12 unless said otherwise"},
                "words": {
                    "type": "boolean",
                    "description": "write down speech; without it DevFlow decides by what it hears",
                },
            },
            "file",
        ),
        "annotations": _READ,
    },
    {
        "name": "media_sounds",
        "description": (
            "Find recordings and music by words (English or Italian: material, event, mood) in "
            "DevFlow's kit: effects, interface, cuts, ambience, loops in 14 styles, all free of "
            "duties. Pages play them by name with df.sound.play without copying. `more` also "
            "looks in a CC0 effects collection and at Wikimedia Commons (English words only). "
            "`take` puts sounds into the project with their credits: for a game, for media_edit, "
            "or to use one that `more` found."
        ),
        "inputSchema": _object(
            {
                "words": {**_FILE, "description": "e.g. heavy sword hit, or bosco di notte"},
                "longest": {**_NUMBER, "description": "seconds a sound may last"},
                "more": {"type": "boolean", "description": "when the kit has nothing that fits"},
                "take": {
                    "type": "array",
                    "items": _FILE,
                    "description": "names or ids from a search",
                },
                "folder": {**_FILE, "description": f"for take; {sounds.FOLDER} unless said"},
            }
        ),
        "annotations": {**_WRITE, "openWorldHint": True},
    },
    {
        "name": "media_icons",
        "description": (
            "Search the user's own collection of icons by name and see what is there as one "
            "numbered sheet; without words you page through all of it. `take` copies the chosen "
            "ones into the project as PNG. Use one only where it fits the style and is at least "
            "as good as what you would draw; otherwise draw your own. All icons of one "
            "interface must look like one set."
        ),
        "inputSchema": _object(
            {
                "words": {**_FILE, "description": "several names for the thing: coin gold money"},
                "page": {**_INT, "description": "the next 40, from 1"},
                "take": {"type": "array", "items": _FILE, "description": "names from the sheet"},
                "folder": {**_FILE, "description": "for take; assets/icons unless said"},
            }
        ),
        "annotations": _WRITE,
    },
    {
        "name": "media_record",
        "description": (
            "Film the open window of Roblox Studio, Roblox or Maya (Windows), without sound. "
            "With seconds 0 it takes one picture: do that first, find the 3D view in it and "
            "give its edges in `crop`. Start the action or the camera move, then film."
        ),
        "inputSchema": _object(
            {
                "window": {"enum": list(record.PROGRAMS)},
                "out": {**_FILE, "description": ".mp4, or .png with seconds 0"},
                "seconds": {**_NUMBER, "maximum": record.MAX_SECONDS},
                "fps": {**_INT, "default": 30},
                "crop": {
                    "type": "object",
                    "description": "fractions of the window, 0 to 1",
                    "properties": {k: _NUMBER for k in ("left", "top", "right", "bottom")},
                },
            },
            "window",
            "out",
            "seconds",
        ),
        "annotations": _WRITE,
    },
    {
        "name": "media_collect",
        "description": (
            "Copy the pictures your tools returned in this task (Studio and Maya captures, "
            "newest first) and the files the user attached into a folder of the project, so "
            "that pages and edits can use them."
        ),
        "inputSchema": _object(
            {
                "folder": {**_FILE, "description": "e.g. media/shots"},
                "newest": {**_INT, "description": "how many captures; 6 unless said otherwise"},
            },
            "folder",
        ),
        "annotations": _WRITE,
    },
]


def image(data: bytes) -> dict[str, Any]:
    kind = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
    return {"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": kind}


def shown(pictures: list[bytes], *lines: str) -> dict[str, Any]:
    said = {"type": "text", "text": "\n".join(line for line in lines if line)}
    return {"content": [*(image(p) for p in pictures), said], "isError": False}


class MediaTools:
    name = "devflow-media"
    instructions = INSTRUCTIONS
    tools = TOOLS
    workers = 2

    def __init__(
        self,
        asker: InlineApprovals,
        *,
        home: Path,
        root: Path,
        captures: Path | None = None,
        attached: Path | None = None,
        ask: bool = True,
        made: Callable[[str, list[str]], None] = lambda file, used: None,
        library: sounds.Sounds | None = None,
        icon_folders: Callable[[], list[Path]] = list,
    ) -> None:
        """``made`` is told of every finished file and of the project's files that went
        into it."""
        self.asker = asker
        self.made = made
        self.home = home
        self.places = Places(root, *([attached] if attached else []))
        self.captures = captures
        self.attached = attached
        self.ask = ask
        self.library = library or sounds.Sounds()
        self.icon_folders = icon_folders
        self._getting = threading.Lock()
        self._deaf = ""  # why sounds are not named: asked and told once

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        works: dict[str, Callable[..., dict[str, Any]]] = {
            "media_render": self._render,
            "media_edit": self._edit,
            "media_look": self._look,
            "media_watch": self._watch,
            "media_sounds": self._sounds,
            "media_icons": self._icons,
            "media_record": self._record,
            "media_collect": self._collect,
        }
        if name not in works:
            return text(f"unknown tool {name}", error=True)
        return works[name](args, stop, notify)

    def _ffmpeg(self, stop: threading.Event, notify: Notify) -> Path:
        with self._getting:
            found = tools.ffmpeg(self.home)
            if found is not None:
                return found
            source = tools.package()
            if source is None:
                raise tools.ToolMissing("FFmpeg is not installed; ask the user to install it")
            if not self._agreed(source.size, stop, notify):
                raise tools.ToolMissing(
                    "the user did not agree to install FFmpeg, so videos and sounds cannot be "
                    "made; pictures can"
                )
            return tools.install_ffmpeg(self.home, stop, notify)

    def _agreed(self, more: int, stop: threading.Event, notify: Notify) -> bool:
        """One question for all of it, so that work that runs alone waits only once.
        ``more``: bytes of FFmpeg, 0 when it is there."""
        mark = self.home / tools.FOLDER / tools.AGREED
        if mark.is_file():
            return True
        listen, speech = (tools.listening_size(speech=s) or 0 for s in (False, True))
        parts = [f"FFmpeg to make and read videos ({more // 1_000_000} MB)"] if more else []
        if listen:
            parts.append(
                f"sherpa-onnx to recognise sounds ({listen // 1_000_000} MB) and, the first time "
                f"somebody speaks in a video, words ({speech // 1_000_000} MB)"
            )
        answer = self.asker.ask(
            ActionCategory.INSTALL_CAPABILITY,
            key="install:media-tools",
            target="FFmpeg and the listening tools" if more else "the listening tools",
            description=(
                f"To see and hear videos DevFlow needs free programs: {' and '.join(parts)}. It "
                "downloads them from the Python package index and Hugging Face and checks that "
                "they are exactly the expected files."
            ),
            consequences=(
                f"They are kept in {self.home / tools.FOLDER} and used only by DevFlow. Your "
                "videos are examined on this computer. It is asked for once."
            ),
            remember_label=None,
            stop=stop,
            notify=notify,
        )
        if answer.allowed:
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.touch()
        return answer.allowed

    def _listener(self, stop: threading.Event, notify: Notify) -> hear.Listener | None:
        """The listening tools, or None: then ``_deaf`` says why."""
        with self._getting:
            found = tools.listener(self.home)
            if found is not None or self._deaf:
                return found
            try:
                if tools.listening_size(speech=False) is None:
                    raise tools.ToolMissing("no listening programs are known for this system")
                if not self._agreed(0, stop, notify):
                    raise tools.ToolMissing("the user did not agree to install the listening tools")
                return tools.install_listener(self.home, stop, notify)
            except DevFlowError as exc:
                self._deaf = str(exc)
                return None

    def _render(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        page = self.places.source(args.get("page"))
        out = self.places.target(args.get("out"), (*MADE, PAPER))
        shot = Shot(
            width=int(edit_mod.number(args, "width", 1920, 16, 3840)),
            height=int(edit_mod.number(args, "height", 1080, 16, 3840)),
            seconds=edit_mod.number(args, "seconds", 0, 0, 600),
            fps=int(edit_mod.number(args, "fps", 30, 1, 60)),
            at=edit_mod.number(args, "at", 0, 0, 600),
            transparent=bool(args.get("transparent")),
        )
        made = render(
            self.places,
            page,
            out,
            shot,
            browsers=tools.browsers(),
            ffmpeg=lambda: self._ffmpeg(stop, notify),
            stopped=stop.is_set,
            notify=notify,
        )
        self.made(self.places.named(out), [])
        lines = [f"made {self.places.named(out)} ({out.stat().st_size // 1024} KB)", *made.notes]
        if made.pictures:
            return shown(made.pictures, *lines)
        if out.suffix.lower() in VIDEOS and not made.sound:
            lines.append("the page has no soundtrack function: the video is silent")
        return self._seen(out, args, stop, notify, lines, frames=6)

    def _edit(self, args: dict[str, Any], stop: threading.Event, notify: Notify) -> dict[str, Any]:
        out = self.places.target(args.get("out"), (".mp4",))
        ffmpeg = self._ffmpeg(stop, notify)
        notify("putting the video together")
        length, notes = edit_mod.edit(self.places, args, out, ffmpeg, stopped=stop.is_set)
        parts = [
            *(args.get("clips") or []),
            *(args.get("layers") or []),
            *(args.get("sounds") or []),
        ]
        self.made(
            self.places.named(out),
            [self.places.named(self.places.source(p["file"])) for p in parts],
        )
        lines = [f"made {self.places.named(out)}, {length:.2f} s", *notes]
        return self._seen(out, {}, stop, notify, lines, frames=12)

    def _look(self, args: dict[str, Any], stop: threading.Event, notify: Notify) -> dict[str, Any]:
        path = self.places.source(args.get("file"))
        if path.suffix.lower() not in MADE:
            raise DevFlowError(f"media_look shows {', '.join(MADE)}")
        frames = int(edit_mod.number(args, "frames", 9, 1, look.MAX_FRAMES))
        return self._seen(path, args, stop, notify, [], frames=frames)

    def _watch(self, args: dict[str, Any], stop: threading.Event, notify: Notify) -> dict[str, Any]:
        path = self.places.source(args.get("file"))
        if path.suffix.lower() not in WATCHED:
            raise DevFlowError(f"media_watch takes {', '.join(WATCHED)}")
        ffmpeg, stopped = self._ffmpeg(stop, notify), stop.is_set
        info = look.probe(ffmpeg, path)
        if info.seconds is None:
            raise DevFlowError(f"{path.name} has no length; media_look shows a picture")
        start = edit_mod.number(args, "start", 0, 0, 1e5)
        end = min(edit_mod.number(args, "end", info.seconds, 0, 1e5), info.seconds)
        if not start < end:
            raise DevFlowError(f"it lasts {info.seconds:.2f} s; choose a part inside it")
        notes = []
        if end - start > watch.MAX_SECONDS:
            end = start + watch.MAX_SECONDS
            notes.append(f"only the part up to {end:g} s was watched; go on with `start`")
        w = watch.Watched(info, start, end)
        if info.video:
            notify("watching")
            w.seen = watch.see(ffmpeg, path, start, end, stopped=stopped)
            if end - start == info.seconds and info.seconds <= 60:
                w.loop = watch.alike(ffmpeg, path, start, end, stopped=stopped)
        if info.audio:
            notify("listening")
            w.curves = hear.curves(ffmpeg, path, start, end, stopped=stopped)
            w.hits, w.beat = hear.hits(w.curves), hear.beat(w.curves)
            notes += self._listen(ffmpeg, path, w, args.get("words"), stop, notify)
        frames = int(edit_mod.number(args, "frames", 12, 1, look.MAX_FRAMES))
        lines = [info.text, *notes, *watch.story(w)]
        if start == 0 and end == info.seconds:
            measured = look.measure(ffmpeg, path, info, stopped=stopped)
            lines += [
                n for n in measured if n.startswith(("loudness", "black", "silence", "no sound"))
            ]
        if not info.video:
            return shown([look.waveform(ffmpeg, path, info, stopped=stopped)], *lines)
        picture, moments = look.sheet(
            ffmpeg, path, info, start=start, end=end,
            chosen=watch.moments(w, frames), stopped=stopped,
        )  # fmt: skip
        shot = ", ".join(f"{m:g}" for m in moments)
        return shown([picture], f"the frames, row by row, are at {shot} s", *lines)

    def _listen(
        self,
        ffmpeg: Path,
        path: Path,
        w: watch.Watched,
        words: object,
        stop: threading.Event,
        notify: Notify,
    ) -> list[str]:
        """Name the sounds and write down the words; what was not possible is told."""
        listener = self._listener(stop, notify)
        if listener is None:
            return [f"sounds are not named and words not written down: {self._deaf}"]
        try:
            w.heard = hear.names(ffmpeg, listener, path, w.start, w.end, stopped=stop.is_set)
            if words is True or (words is None and hear.has_voice(w.heard)):
                notify("writing down what is said")
                with self._getting:
                    tools.install_speech(self.home, stop, notify)
                w.said, w.language = hear.speech(
                    ffmpeg, listener, path, w.start, w.end, stopped=stop.is_set
                )
                if w.end - w.start > hear.MAX_SPEECH:
                    return [f"words are written down for the first {hear.MAX_SPEECH:g} s only"]
        except DevFlowError as exc:
            return [f"part of the listening did not work: {exc}"]
        return []

    def _seen(
        self,
        path: Path,
        args: dict[str, Any],
        stop: threading.Event,
        notify: Notify,
        lines: list[str],
        *,
        frames: int,
    ) -> dict[str, Any]:
        ffmpeg, stopped = self._ffmpeg(stop, notify), stop.is_set
        info = look.probe(ffmpeg, path)
        lines = [*lines, info.text]
        if info.seconds is None or path.suffix.lower() in PICTURES[:-1]:
            pictures = [look.smaller(ffmpeg, path, 1280, stopped=stopped)]
            if max(info.width or 0, info.height or 0) > 640:
                pictures.append(look.smaller(ffmpeg, path, 320, stopped=stopped))
                lines.append("the second picture is the same at 320 pixels, as in a list")
            return shown(pictures, *lines)
        notes = look.measure(ffmpeg, path, info, stopped=stopped)
        if not info.video or path.suffix.lower() in SOUNDS:
            return shown([look.waveform(ffmpeg, path, info, stopped=stopped)], *lines, *notes)
        start = edit_mod.number(args, "start", 0, 0, 1e5)
        end = edit_mod.number(args, "end", info.seconds, 0, 1e5)
        picture, moments = look.sheet(
            ffmpeg, path, info, start=start, end=end, count=frames, stopped=stopped
        )
        shot = ", ".join(f"{m:g}" for m in moments)
        return shown([picture], *lines, f"the frames, row by row, are at {shot} s", *notes)

    def _sounds(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        names = [str(n) for n in args.get("take") or []]
        if names:
            return self._take(names, str(args.get("folder") or sounds.FOLDER), stop, notify)
        words = str(args.get("words") or "")
        longest = edit_mod.number(args, "longest", 0, 0, 600)
        found = sounds.search(words, longest=longest)
        lines = [sounds.told(name) for name in found]
        if not lines:
            lines.append("the kit has nothing for these words; try the material or the event")
        if args.get("more"):
            lines += self._more(words, longest, stop, notify)
        return text("\n".join(lines))

    def _icons(self, args: dict[str, Any], stop: threading.Event, notify: Notify) -> dict[str, Any]:
        folders = self.icon_folders()
        if not folders:
            return text(
                "The user has no icon collection that DevFlow knows of (Settings > Your icons). "
                "Draw your own."
            )
        have = icons.all_in(folders)
        if names := [str(n) for n in args.get("take") or []]:
            by_name = {i.name: i for i in have}
            if unknown := [n for n in names if n not in by_name]:
                raise DevFlowError(f"not in the collection: {', '.join(unknown[:5])}")
            lines = []
            for name in names:
                file = re.sub(r"[^\w\-]+", "-", Path(name).stem).strip("-") or "icon"
                out = self.places.target(f"{args.get('folder') or 'assets/icons'}/{file}.png")
                icons.take(by_name[name], out, tools.browsers())
                lines.append(self.places.named(out))
            return text("\n".join(lines))
        words = str(args.get("words") or "")
        fits = have
        if words.strip():
            texts = (((sounds.folded(icons.words_of(i.name)), 1),) for i in have)
            fits = [have[n] for n in sounds.best(words, texts, len(have))]
        if not fits:
            kinds = sorted({i.name.rpartition("/")[0] for i in have} - {""})
            return text(
                f"None of the {len(have)} names fits these words. Without words you see all of "
                f"them, {icons.SHEET} at a time."
                + (f" The folders there: {', '.join(kinds[:60])}" if kinds else "")
            )
        page = int(edit_mod.number(args, "page", 1, 1, 10_000))
        now = fits[(page - 1) * icons.SHEET : page * icons.SHEET]
        if not now:
            return text(f"there are only {-(-len(fits) // icons.SHEET)} pages")
        pictures = icons.sheet(now, Path("sheet.png"), tools.browsers(), stop.is_set)
        lines = [f"{n}: {i.name} ({icons.pixels(i.path)})" for n, i in enumerate(now, 1)]
        more = len(fits) - page * icons.SHEET
        left = [f"{more} more fit: page {page + 1}"] if more > 0 else []
        return shown(pictures, *lines, *left)

    def _more(self, words: str, longest: float, stop: threading.Event, notify: Notify) -> list[str]:
        found = self.library.archive(words, longest=longest)
        notes = []
        if self._may_go_online(
            "search",
            "Wikimedia Commons",
            f"Look for sounds at Wikimedia Commons (commons.wikimedia.org) with the words "
            f"\u201c{words}\u201d.",
            "The words of the search go to Wikimedia. Nothing is downloaded yet.",
            "Allow looking for sounds online for the rest of this task",
            stop,
            notify,
        ):
            try:
                found += self.library.commons(words, longest=longest)
            except DevFlowError as exc:
                notes.append(f"Wikimedia Commons was of no help: {exc}")
        else:
            notes.append("Wikimedia Commons was not asked: the user did not agree")
        lines = [
            f"{f.id}: {f.about} ({f.seconds:g} s, {f.size / 1e6:.1f} MB, {f.licence}, "
            f"{f.author}{', must be named' if f.must_be_named else ''}, {f.page})"
            for f in found
        ]
        return ["", "from outside, not heard and not levelled by DevFlow:", *lines, *notes]

    def _take(
        self, names: list[str], folder: str, stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        place = self.places.target(f"{folder}/x.ogg").parent
        outside = [self.library.named(n) for n in names if n not in sounds.kit()]
        if outside:
            said = "; ".join(f"{f.file} ({f.licence}, {f.author}, {f.page})" for f in outside)
            size = sum(f.size for f in outside) / 1e6
            if not self._may_go_online(
                "take",
                f"{len(outside)} sounds" if len(outside) > 1 else outside[0].file,
                f"Download {said}: {size:.1f} MB, into {self.places.named(place)}.",
                "The files stay in the project until you delete them; where they are from is "
                f"written into {sounds.CREDITS} beside them.",
                "Allow every sound with a free licence for the rest of this task",
                stop,
                notify,
            ):
                return text("the user did not approve this download", error=True)
            notify("downloading sounds")
        taken = self.library.take(names, place)
        lines = [f"{self.places.named(place)}/{f}" for f in taken.files]
        if taken.owed:
            lines.append(
                "These licences ask for a credit: tell the user to put it where players or "
                "viewers find it (description, credits screen):"
            )
            lines += taken.owed
        return text("\n".join(lines))

    def _may_go_online(
        self,
        key: str,
        target: str,
        description: str,
        consequences: str,
        remember: str,
        stop: threading.Event,
        notify: Notify,
    ) -> bool:
        return (
            not self.ask
            or self.asker.ask(
                ActionCategory.INSTALL_CAPABILITY,
                key=f"sounds:{key}",
                target=target,
                description=description,
                consequences=consequences,
                remember_label=remember,
                stop=stop,
                notify=notify,
            ).allowed
        )

    def _record(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        program = str(args.get("window"))
        seconds = edit_mod.number(args, "seconds", 0, 0, record.MAX_SECONDS)
        out = self.places.target(args.get("out"), (".mp4",) if seconds else (".png",))
        title = record.PROGRAMS.get(program, (program,))[0]
        crop = args.get("crop")
        if crop is not None and not (
            isinstance(crop, dict) and all(isinstance(v, (int, float)) for v in crop.values())
        ):
            raise DevFlowError("crop must hold fractions: left, top, right, bottom")
        if self.ask:
            what = f"for {seconds:g} seconds" if seconds else "once, as a picture"
            answer = self.asker.ask(
                ActionCategory.GRANT_PERMISSION,
                key=f"record:{program}",
                target=f"the window of {title}",
                description=f"Film the window of {title} {what}, into {self.places.named(out)}.",
                consequences=(
                    "Whatever is visible in that part of the screen gets into the file. The file "
                    "stays on this computer; Claude sees some of its frames."
                ),
                remember_label=f"Allow filming {title} for the rest of this task",
                stop=stop,
                notify=notify,
            )
            if not answer.allowed:
                return text("the user did not agree to filming; nothing was recorded", error=True)
        ffmpeg = self._ffmpeg(stop, notify)
        notify(f"filming {title}")
        area = record.record(
            ffmpeg,
            program,
            out,
            seconds=seconds,
            fps=int(edit_mod.number(args, "fps", 30, 1, 60)),
            crop=crop,
            stopped=stop.is_set,
        )
        self.made(self.places.named(out), [])
        made = f"made {self.places.named(out)}, {area.width}x{area.height}"
        return self._seen(out, {}, stop, notify, [made], frames=6)

    def _collect(
        self, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        folder = self.places.target(f"{args.get('folder') or 'media/shots'}/x.png").parent
        newest = int(edit_mod.number(args, "newest", 6, 0, 100))
        lines: list[str] = []
        for source in self._captured()[:newest]:
            # The time in the name keeps them in order, whatever is collected later.
            name = f"shot-{int(source.stat().st_mtime * 1000)}{source.suffix}"
            shutil.copyfile(source, folder / name)
            lines.append(f"{self.places.named(folder / name)} (from your tools)")
        attached = sorted(self.attached.rglob("*")) if self.attached else []
        for source in attached:
            if source.is_file() and source.suffix.lower() in MADE:
                name = re.sub(r"[^\w.\-]+", "-", source.name)
                shutil.copyfile(source, folder / name)
                lines.append(f"{self.places.named(folder / name)} (attached by the user)")
        return text("\n".join(lines) or "there are no captures and no attached media yet")

    def _captured(self) -> list[Path]:
        if self.captures is None or not self.captures.is_dir():
            return []
        files = [p for p in self.captures.iterdir() if p.suffix.lower() in PICTURES]
        return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)
