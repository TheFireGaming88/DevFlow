"""Pages become pictures, videos and sounds, and FFmpeg joins them: with the real programs.

Without a browser or FFmpeg on this computer the tests that need them are skipped; the CI
has both on every system.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import re
import shutil
import sys
import threading
import zipfile
from pathlib import Path
from typing import Any

import pytest

from devflow.errors import DevFlowError
from devflow.mcp import maya_shapes as shapes
from devflow.mcp.media_server import TOOLS, MediaTools
from devflow.media import hear, look, record, tools
from devflow.media.files import Places, served
from devflow.media.render import Shot
from devflow.skills.service import GUIDES
from tests.maya_scene import scene

FFMPEG = shutil.which("ffmpeg")


def _browsers() -> list[Path]:
    try:
        return tools.browsers()
    except DevFlowError:
        return sorted(Path("/opt/pw-browsers").glob("chromium-*/chrome-linux*/chrome"))[:1]


BROWSERS = _browsers()
needs_browser = pytest.mark.skipif(not BROWSERS, reason="no browser on this computer")
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="no FFmpeg on this computer")

SCENE = """<!doctype html><meta charset=utf-8>
<style>
  body { margin: 0; background: rgb(200, 30, 60); overflow: hidden }
  #box { width: 40px; height: 100vh; background: rgb(20, 220, 90);
         animation: go 1s linear forwards }
  @keyframes go { to { transform: translateX(280px) } }
</style>
<div id=box></div><script src=scene.js></script>"""
SCRIPT = """
window.steps = [];
setTimeout(() => steps.push("half"), 500);
setInterval(() => steps.push("tick"), 250);
const draw = (t) => { steps.push(Math.round(t)); requestAnimationFrame(draw); };
requestAnimationFrame(draw);
window.soundtrack = (ctx, seconds) => {
  const tone = ctx.createOscillator(), level = ctx.createGain();
  tone.frequency.value = 440; level.gain.value = 0.3;
  tone.connect(level).connect(ctx.destination); tone.start(); tone.stop(seconds);
};
"""


class Asker:
    """Answers DevFlow's question as told, and remembers what was asked."""

    task_id = None

    def __init__(self, allowed: bool = True) -> None:
        self.allowed = allowed
        self.asked: list[dict[str, Any]] = []

    def ask(self, category: Any, **given: Any) -> Any:
        self.asked.append({"category": category, **given})
        return type("Answer", (), {"allowed": self.allowed, "refused": not self.allowed})()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    if BROWSERS:
        monkeypatch.setattr(tools, "browsers", lambda: BROWSERS)
    root = tmp_path / "my game"
    root.mkdir()
    (root / "scene.html").write_text(SCENE, encoding="utf-8")
    (root / "scene.js").write_text(SCRIPT, encoding="utf-8")
    return root


def server(project: Path, **given: Any) -> MediaTools:
    asker = given.pop("asker", Asker())
    return MediaTools(asker, home=project.parent / "home", root=project, **given)


def call(media: MediaTools, name: str, **args: Any) -> tuple[str, list[bytes]]:
    done = media.call(name, args, threading.Event(), lambda _: None)
    said = "\n".join(c["text"] for c in done["content"] if c["type"] == "text")
    assert not done["isError"], said
    pictures = [base64.b64decode(c["data"]) for c in done["content"] if c["type"] == "image"]
    return said, pictures


def pixel(path: Path, moment: float, x: int, y: int) -> tuple[int, int, int]:
    """One pixel of a video, as a player shows it."""
    from devflow.core.processes import run

    done = run(
        [str(FFMPEG), "-loglevel", "error", "-ss", str(moment), "-i", str(path), "-frames:v", "1",
         "-vf", f"scale=in_color_matrix=bt709,format=rgb24,crop=2:2:{x}:{y}",
         "-f", "rawvideo", "-"],
        timeout=60,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    return done.stdout[0], done.stdout[1], done.stdout[2]


def near(got: tuple[int, int, int], wanted: tuple[int, int, int], by: int = 12) -> bool:
    return all(abs(a - b) <= by for a, b in zip(got, wanted, strict=True))


@needs_browser
def test_a_page_becomes_a_picture_without_ffmpeg(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tools, "ffmpeg", lambda home: None)
    media = server(project)
    said, pictures = call(
        media, "media_render", page="scene.html", out="media/a.png", width=1280, height=720, at=0.5
    )
    assert (project / "media/a.png").read_bytes().startswith(b"\x89PNG")
    assert "made media/a.png" in said and "320 pixels" in said
    assert len(pictures) == 2  # as it is, and as small as in a list
    assert media.asker.asked == []  # type: ignore[attr-defined]


@needs_browser
def test_a_browser_that_does_not_start_is_not_the_end(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # This Python does not know a browser's options: it says so and ends.
    broken = Path(sys.executable)
    monkeypatch.setattr(tools, "browsers", lambda: [broken, *BROWSERS])
    call(server(project), "media_render", page="scene.html", out="a.png")
    monkeypatch.setattr(tools, "browsers", lambda: [broken])
    with pytest.raises(DevFlowError, match=r"ended at once: .*more information"):
        server(project).call(
            "media_render",
            {"page": "scene.html", "out": "b.png"},
            threading.Event(),
            lambda _: None,
        )


@needs_browser
@needs_ffmpeg
def test_every_frame_shows_its_own_moment(project: Path) -> None:
    said, pictures = call(
        server(project), "media_render", page="scene.html", out="a.mp4",
        width=320, height=180, seconds=1, fps=20,
    )  # fmt: skip
    assert "320x180, 1.00 s, 20 fps, h264, aac" in said and len(pictures) == 1
    red, green = (200, 30, 60), (20, 220, 90)
    # The box is 40 pixels wide and crosses 280 pixels in one second.
    assert near(pixel(project / "a.mp4", 0, 10, 90), green)
    assert near(pixel(project / "a.mp4", 0.5, 160, 90), green)
    assert near(pixel(project / "a.mp4", 0.5, 60, 90), red)
    assert near(pixel(project / "a.mp4", 0.9, 270, 90), green)
    loud = re.search(r"loudness (-[\d.]+) LUFS", said)
    assert loud and -20 < float(loud[1]) < -8


@needs_browser
@needs_ffmpeg
def test_a_title_is_laid_over_joined_clips(project: Path) -> None:
    media = server(project)
    title = "<body style='margin:0'><div style='width:50px;height:50px;background:#fff'></div>"
    (project / "title.html").write_text(title, encoding="utf-8")
    for colour in ("0000ff", "00c000"):
        page = f"<body style='margin:0;background:#{colour}'>"
        (project / f"{colour}.html").write_text(page, encoding="utf-8")
    size = {"width": 320, "height": 180}
    call(media, "media_render", page="title.html", out="title.png", transparent=True, **size)
    call(media, "media_render", page="0000ff.html", out="one.png", **size)
    call(media, "media_render", page="00c000.html", out="two.mp4", seconds=2, **size)
    call(media, "media_render", page="scene.html", out="tone.wav", seconds=1)
    said, _ = call(
        media, "media_edit", out="cut.mp4", fps=30, **size,
        clips=[
            {"file": "one.png", "seconds": 1.5},
            {"file": "two.mp4", "start": 0.5, "join": {"type": "fade", "seconds": 0.5}},
            {"file": "one.png", "seconds": 1, "look": "eq=brightness=0.1"},
        ],
        layers=[{"file": "title.png", "at": 0.2, "until": 1.8, "x": 100, "y": 20}],
        sounds=[{"file": "tone.wav", "at": 1, "volume": 0.8, "fade_out": 0.3}],
    )  # fmt: skip
    assert "made cut.mp4, 3.50 s" in said and "silence" in said
    cut = project / "cut.mp4"
    assert near(pixel(cut, 0.1, 110, 30), (0, 0, 255))
    assert near(pixel(cut, 0.5, 110, 30), (255, 255, 255))
    assert near(pixel(cut, 0.5, 10, 10), (0, 0, 255))
    assert near(pixel(cut, 2.2, 110, 30), (0, 192, 0))
    assert not near(pixel(cut, 1.25, 10, 10), (0, 0, 255)), "the clips do not fade into another"


@needs_ffmpeg
def test_a_look_says_what_eyes_and_ears_would_notice(project: Path) -> None:
    code, said = look.call(
        Path(str(FFMPEG)), "-y", "-f", "lavfi", "-i", "color=black:s=320x180:d=1",
        "-f", "lavfi", "-i", "testsrc2=s=320x180:d=2", "-filter_complex", "[0][1]concat=n=2",
        str(project / "x.mp4"),
    )  # fmt: skip
    assert code == 0, said
    said, pictures = call(server(project), "media_look", file="x.mp4", frames=4)
    assert "black from 0.0 to 1.0 s" in said and "no sound" in said
    assert "are at 0.38, 1.12, 1.88, 2.62 s" in said and len(pictures) == 1


CLIP = """
[0]drawbox=x=mod(t*200\\,300):y=40:w=60:h=60:color=white:t=fill[a];
[a][1][2]concat=n=3:v=1[v];
aevalsrc='0.8*sin(2*PI*70*t)*exp(-14*mod(t\\,0.5))':d=6[s]
"""


@needs_ffmpeg
def test_a_video_is_watched_and_heard_on_one_time_line(project: Path) -> None:
    code, said = look.call(
        Path(str(FFMPEG)), "-y", "-f", "lavfi", "-i", "color=navy:s=320x180:d=2:r=30",
        "-f", "lavfi", "-i", "testsrc2=s=320x180:d=2:r=30",
        "-f", "lavfi", "-i", "color=red:s=320x180:d=2:r=30",
        "-filter_complex", CLIP.replace("\n", ""), "-map", "[v]", "-map", "[s]",
        str(project / "x.mp4"),
    )  # fmt: skip
    assert code == 0, said
    asker = Asker(allowed=False)
    media = server(project, asker=asker)
    said, pictures = call(media, "media_watch", file="x.mp4")
    assert len(pictures) == 1 and "the frames, row by row, are at 0.1," in said
    assert "2 cuts at 2.00, 4.00 s" in said and "2 of 2 cuts fall on a beat" in said
    assert "beat: 120 bpm, steady" in said, said
    assert "WEAK: nothing moves from 4.0 to 6.0 s" in said
    assert "movement" in said and "loudness" in said
    # Without the listening tools the rest still works, and the user is asked once only.
    assert "sounds are not named" in said and "did not agree" in said
    call(media, "media_watch", file="x.mp4", start=1.8, end=2.4, frames=4)
    assert len(asker.asked) == 1
    with pytest.raises(DevFlowError, match="it lasts 6"):
        media.call("media_watch", {"file": "x.mp4", "start": 9}, threading.Event(), print)


def test_what_the_listening_programs_say_is_read() -> None:
    said = """AudioEvent(name="Speech", index=0, prob=0.93)
AudioEvent(name="Narration, monologue", index=3, prob=0.41)
AudioEvent(name="Music", index=137, prob=0.12)
Elapsed seconds: 0.4"""
    assert hear.tags(said) == [("Speech", 0.93), ("Narration, monologue", 0.41)]
    assert hear.has_voice([hear.Heard(0, 2, hear.tags(said))])
    spoken = (
        '{"lang": "it", "text": " Guarda qui. E ora?", "segment_timestamps": [0.0, 2.5], '
        '"segment_durations": [2.5, 4.0], "segment_texts": [" Guarda qui.", " E ora?"]}'
    )
    found, language = hear.words(f"started\n{spoken}\ndone", 28, 5)
    assert language == "it"
    assert found == [hear.Said(28, 30.5, "Guarda qui."), hear.Said(30.5, 33, "E ora?")]
    assert hear.words('{"lang": "en", "text": "[Music]"}', 0, 5)[0] == []


def test_listening_is_offered_with_its_size(project: Path) -> None:
    size, words = tools.listening_size(speech=False), tools.listening_size(speech=True)
    if size is None:
        pytest.skip("no listening programs for this system")
    assert words is not None and 60e6 < size < 90e6 and 300e6 < words < 400e6
    asker = Asker()
    media = server(project, asker=asker)
    assert media._agreed(39_000_000, threading.Event(), lambda _: None)
    assert "39 MB" in asker.asked[0]["description"]
    # One yes covers all of it, also for the next piece of work.
    again = server(project, asker=Asker(allowed=False))
    assert again._agreed(0, threading.Event(), lambda _: None)


@needs_browser
def test_a_page_reaches_the_project_and_nothing_else(project: Path) -> None:
    (project.parent / "secret.txt").write_text("private")
    (project / ".env").write_text("KEY=1")
    (project / "data.json").write_text('{"ok": 1}')
    (project / "spy.html").write_text(
        """<script>window.ready = (async () => {
          const all = [];
          for (const url of ["data.json", "../secret.txt", "..%2Fsecret.txt", ".env",
                             "file:///etc/hosts", "https://example.com/"]) {
            const got = await fetch(url).then((r) => r.status, () => "refused");
            all.push(url + " " + got);
          }
          console.error(all.join(", "));
        })();</script>"""
    )
    said, _ = call(
        server(project), "media_render", page="spy.html", out="x.png", width=64, height=64
    )
    assert "data.json 200" in said
    assert ".env 404" in said and "https://example.com/ refused" in said
    assert "hosts refused" in said and "secret.txt 200" not in said


@needs_browser
def test_a_broken_page_says_what_is_wrong(project: Path) -> None:
    (project / "bad.html").write_text("<img src=gone.png><script>missing()</script>")
    said, _ = call(
        server(project), "media_render", page="bad.html", out="x.png", width=64, height=64
    )
    assert "missing is not defined" in said and "cannot be shown: gone.png" in said


def test_files_stay_in_the_project(project: Path) -> None:
    places = Places(project)
    (project.parent / "other.png").write_bytes(b"x")
    for name in ("../other.png", str(project.parent / "other.png"), ".env", ".git/x.png"):
        with pytest.raises(DevFlowError, match="outside the project"):
            places.source(name)
        with pytest.raises(DevFlowError, match="outside the project"):
            places.target(name)
    with pytest.raises(DevFlowError, match="must end with"):
        places.target("run.bat")
    with served(places) as base:
        import urllib.error
        import urllib.request

        with urllib.request.urlopen(base + "scene.html") as page:
            assert page.status == 200
        part = urllib.request.Request(base + "scene.js", headers={"Range": "bytes=1-4"})
        with urllib.request.urlopen(part) as page:
            assert page.status == 206 and len(page.read()) == 4
        with pytest.raises(urllib.error.HTTPError):  # without the secret in the address
            urllib.request.urlopen("/".join(base.split("/")[:3]) + "/scene.html")


@pytest.mark.parametrize(
    ("shot", "kind", "says"),
    [
        (Shot(width=9), ".png", "between 16"),
        (Shot(width=321, seconds=1), ".mp4", "even"),
        (Shot(), ".mp4", "seconds"),
        (Shot(seconds=1, transparent=True), ".mp4", "transparent"),
    ],
)
def test_impossible_sizes_are_refused_in_words(shot: Shot, kind: str, says: str) -> None:
    with pytest.raises(DevFlowError, match=says):
        shot.checked(kind)


@needs_ffmpeg
@pytest.mark.parametrize(
    ("clip", "says"),
    [
        ({"look": "movie=/etc/passwd"}, "only use these filters"),
        ({"look": "curves=psfile=/etc/passwd"}, "only use these filters"),
        ({"fit": "stretch"}, "fit must be"),
        ({"speed": 0}, "speed must be"),
        ({"file": "../x.mp4"}, "outside the project"),
    ],
)
def test_an_edit_refuses_what_it_should_not_do(
    project: Path, clip: dict[str, Any], says: str
) -> None:
    look.call(Path(str(FFMPEG)), "-f", "lavfi", "-i", "color=s=64x64:d=1", str(project / "c.png"))
    spec = {"out": "o.mp4", "clips": [{"file": "c.png", **clip}]}
    with pytest.raises(DevFlowError, match=says):
        server(project).call("media_edit", spec, threading.Event(), lambda _: None)


def test_filming_asks_first_and_only_knows_three_programs(project: Path) -> None:
    media = server(project, asker=Asker(allowed=False))
    args = {"window": "maya", "out": "clip.mp4", "seconds": 5}
    done = media.call("media_record", args, threading.Event(), lambda _: None)
    assert done["isError"] and "did not agree" in done["content"][0]["text"]
    asked = media.asker.asked[0]  # type: ignore[attr-defined]
    assert "Maya" in asked["target"] and "clip.mp4" in asked["description"]
    with pytest.raises(DevFlowError, match="window must be one of"):
        record.record(Path("ffmpeg"), "notepad", project / "x.mp4", seconds=1, fps=30)
    area = record.Area(100, 50, 1001, 801).part({"left": 0.25, "top": 0.1, "right": 0.75})
    assert (area.x, area.y, area.width, area.height) == (350, 130, 500, 720)


@pytest.mark.skipif(sys.platform != "win32", reason="gdigrab is Windows only")
@needs_ffmpeg
def test_part_of_the_screen_is_filmed(project: Path) -> None:
    ffmpeg, here = Path(str(FFMPEG)), record.Area(0, 0, 640, 360)
    for name, seconds in (("a.png", 0.0), ("a.mp4", 1.0)):
        record.record(ffmpeg, "maya", project / name, seconds=seconds, fps=15, find=lambda _: here)
        info = look.probe(ffmpeg, project / name)
        assert (info.width, info.height) == (640, 360)
    with pytest.raises(DevFlowError, match="no open window of Maya"):
        record.window_area("maya")


def test_captures_and_attachments_are_copied_into_the_project(project: Path) -> None:
    captures, attached = project.parent / "captures", project.parent / "attached"
    for folder, name in ((captures, "img_1.png"), (attached, "my logo.png"), (attached, "a.txt")):
        folder.mkdir(exist_ok=True)
        (folder / name).write_bytes(b"\x89PNG")
    media = server(project, captures=captures, attached=attached)
    said, _ = call(media, "media_collect", folder="media/shots")
    made = sorted(p.name for p in (project / "media/shots").iterdir())
    assert made[0] == "my-logo.png" and made[1].startswith("shot-") and len(made) == 2
    assert "attached by the user" in said and "from your tools" in said


def test_ffmpeg_is_fetched_once_after_a_yes_and_only_if_it_is_the_right_file(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = b"#!/bin/sh\nexit 0\n" + b"#" * 1_100_000
    package = project.parent / "pkg.whl"
    with zipfile.ZipFile(package, "w") as bundle:
        bundle.writestr("imageio_ffmpeg/binaries/README.md", "x")
        bundle.writestr("imageio_ffmpeg/binaries/ffmpeg-test", program)
    data = package.read_bytes()

    class Files(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:
            pass

    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{web.server_address[1]}/"
    monkeypatch.setattr(tools.shutil, "which", lambda name, **_: None)
    home, stop = project.parent / "home", threading.Event()
    wrong = tools.Package("p", "0" * 64, len(data))
    with pytest.raises(DevFlowError, match="not the expected file"):
        tools.install_ffmpeg(home, stop, source=wrong, base=base)
    assert tools.ffmpeg(home) is None
    assert list((home / "tools").iterdir()) == []

    right = tools.Package("p", hashlib.sha256(data).hexdigest(), len(data))
    monkeypatch.setattr(tools, "package", lambda: right)
    refused = server(project, asker=Asker(allowed=False))
    with pytest.raises(DevFlowError, match="did not agree"):
        refused._ffmpeg(stop, lambda _: None)
    if sys.platform != "win32":  # the stand-in is a shell script
        monkeypatch.setattr(tools, "_BASE", base)
        monkeypatch.setattr(tools.install_ffmpeg, "__kwdefaults__", {"source": None, "base": base})
        media = server(project)
        got = media._ffmpeg(stop, lambda _: None)
        assert got.is_file() and media._ffmpeg(stop, lambda _: None) == got
        assert len(media.asker.asked) == 1  # type: ignore[attr-defined]
    web.shutdown()


def test_every_tool_is_described() -> None:
    assert [t["name"] for t in TOOLS] == [
        "media_render", "media_edit", "media_look", "media_watch", "media_sounds",
        "media_icons", "media_record", "media_collect",
    ]  # fmt: skip
    for tool in TOOLS:
        assert set(tool["inputSchema"]["required"]) <= set(tool["inputSchema"]["properties"])


def _examples(guide: str) -> list[str]:
    text = (GUIDES / guide / "SKILL.md").read_text(encoding="utf-8")
    return re.findall(r"```html\n(.*?)```", text, re.DOTALL)


@needs_browser
@needs_ffmpeg
def test_the_examples_of_the_guides_draw_and_sound(project: Path) -> None:
    media = server(project)
    title, track = _examples("devflow-video-director")
    effect = _examples("devflow-sound-design")[0]
    thumbnail, wood = _examples("devflow-image-design")
    (project / "shots").mkdir()
    call(media, "media_render", page="scene.html", out="shots/creature.png", width=64, height=64)
    pages = [
        (title, "title.png", {"width": 1920, "height": 1080, "at": 1.2}),
        (thumbnail, "thumbnail.png", {"width": 1920, "height": 1080}),
        (wood, "wood.png", {"width": 1024, "height": 1024}),
        (track, "track.wav", {"seconds": 6}),
        (effect, "effect.wav", {"seconds": 4}),
    ]
    for source, out, given in pages:
        page = Path(out).with_suffix(".html").name
        (project / page).write_text(source, encoding="utf-8")
        said, _ = call(media, "media_render", page=page, out=out, **given)
        assert "the page reported" not in said, f"{out}: {said}"
    loud, _ = call(media, "media_look", file="track.wav")
    assert "LUFS" in loud and "silen" not in loud, loud


@needs_browser
@needs_ffmpeg
def test_a_model_and_an_effect_act_on_the_stage(project: Path) -> None:
    media = server(project)
    (fx := project / "fx").mkdir()
    effects = re.findall(
        r"```python\n(.*?)```",
        (GUIDES / "devflow-vfx" / "SKILL.md").read_text(encoding="utf-8"),
        re.DOTALL,
    )[0]
    with scene():
        exec(effects, {"shapes": shapes, "FOLDER": project.as_posix()})
        for file in (project / "media" / "fx").iterdir():
            file.replace(fx / file.name)
        shapes.ball("Pet", (1, 1.4, 1), at=(0, 1.4, 0))
        colours = {"Pet": {"colours": ["#0000ff", "#ff0000"], "along": "y"}}
        shapes.paint(colours, str(project / "pet.png"), "Pet_paint", size=64)
        shapes.save("Pet", str(project / "model.obj"))
    smoke, hit = _examples("devflow-vfx")
    turn = _examples("devflow-3d-modeling")[0]
    clip = {"width": 1080, "height": 1080, "seconds": 0.6, "fps": 5}
    for source, out, given in (
        (smoke, "smoke.png", {"width": 1024, "height": 1024, "transparent": True}),
        (hit, "hit.mp4", clip),
        ("<style>body { margin: 0 }</style>" + turn, "turn.png", {"width": 1920, "height": 1080}),
    ):
        page = Path(out).with_suffix(".html").name
        (project / page).write_text(source, encoding="utf-8")
        said, _ = call(media, "media_render", page=page, out=out, **given)
        assert "the page reported" not in said and "cut off" not in said, f"{out}: {said}"
    # The model stands in the middle, red above and blue below: its texture is the right way up.
    (project / "seen.html").write_text(
        """<canvas id=c width=64 height=36></canvas><script>
        window.ready = (async () => {
          const image = new Image(); image.src = "turn.png"; await image.decode();
          const g = c.getContext("2d"); g.drawImage(image, 0, 0, 64, 36);
          const at = (y) => g.getImageData(32, y, 1, 1).data;
          const [high, low] = [at(11), at(24)];
          if (!(high[0] > high[2] + 40 && low[2] > low[0] + 20)) console.error(`${high} ${low}`);
        })();</script>""",
        encoding="utf-8",
    )
    said, _ = call(media, "media_render", page="seen.html", out="seen.png", width=64, height=64)
    assert "the page reported" not in said, said


@needs_browser
@needs_ffmpeg
def test_a_clip_moves_the_figure_and_an_effect_of_the_library_plays(project: Path) -> None:
    media = server(project)
    library = GUIDES.parent / "repertoire" / "library"
    shutil.copytree(library / "effect-kit", project / "kit")
    shutil.copytree(library / "clip-player" / "clips", project / "clips")
    (project / "scenes").mkdir()
    shutil.copy(library / "clip-player" / "scenes" / "clash.json", project / "scenes")
    (project / "pages").mkdir()
    shutil.copy(library / "clip-player" / "pages" / "scene.html", project / "pages")
    (project / "punch.html").write_text(_examples("devflow-animation")[0], encoding="utf-8")
    size = {"width": 960, "height": 720}
    for page, out, moment in (
        ("punch.html", "punch.png", 0.33),
        ("kit/pages/pop.html", "pop.png", 0.5),
        ("kit/pages/aura.html", "aura.png", 1.5),  # its clip comes from DevFlow's own library
        ("pages/scene.html", "scene.png", 4.2),
    ):
        said, _ = call(media, "media_render", page=page, out=out, **size, at=moment)
        assert "the page reported" not in said, f"{out}: {said}"
        assert (project / out).stat().st_size > 20_000, out


@needs_browser
def test_a_stage_says_what_is_missing_and_a_page_what_is_cut_off(project: Path) -> None:
    media = server(project)
    head = "<style>body { margin: 0 }</style><canvas id=c width=300 height=100></canvas><script>"
    (project / "cut.html").write_text(head + "</script>", encoding="utf-8")
    said, _ = call(media, "media_render", page="cut.html", out="cut.png", width=200, height=100)
    assert "300 x 100 reaches beyond the picture of 200 x 100" in said
    for code, fault in (
        ("await (await df.stage(c)).load('none.obj')", "none.obj"),
        ("df.effect(c, 'magic')", "none of slash"),
    ):
        source = head + "window.ready = (async () => { " + code + "; })();</script>"
        (project / "wrong.html").write_text(source, encoding="utf-8")
        with pytest.raises(DevFlowError, match=fault):
            call(media, "media_render", page="wrong.html", out="wrong.png")


@needs_browser
def test_the_stage_uses_the_normals_of_the_file(project: Path) -> None:
    """A baked normal map fits only them. The same square, once as if it leaned to the light
    from above and once away from it."""
    media = server(project)
    for name, up in (("lit", 1), ("dim", -1)):
        (project / f"{name}.obj").write_text(
            "o Wall\nv -1 -1 0\nv 1 -1 0\nv 1 1 0\nv -1 1 0\n"
            f"vn 0 {up * 0.7} 0.7\nf 1//1 2//1 3//1 4//1\n",
            encoding="utf-8",
        )
    (project / "walls.html").write_text(
        """<canvas id=c width=200 height=200></canvas><script>
        window.ready = (async () => {
          const seen = {};
          for (const name of ["lit", "dim"]) {
            const stage = await df.stage(c);
            await stage.load(name + ".obj");
            stage.draw({ yaw: 0, pitch: 0 });
            const flat = document.createElement("canvas"); flat.width = flat.height = 200;
            const g = flat.getContext("2d"); g.drawImage(c, 0, 0);
            const [r, gr, b] = g.getImageData(100, 100, 1, 1).data;
            seen[name] = r + gr + b;
          }
          if (!(seen.lit > seen.dim + 60)) console.error(JSON.stringify(seen));
        })();</script>""",
        encoding="utf-8",
    )
    said, _ = call(media, "media_render", page="walls.html", out="walls.png", width=200, height=200)
    assert "the page reported" not in said, said


@needs_browser
@needs_ffmpeg
def test_the_kit_tiles_and_plays_recordings(project: Path) -> None:
    media = server(project)
    (project / "kit.html").write_text(
        """<!doctype html><meta charset=utf-8><canvas id=c width=64 height=64></canvas>
        <canvas id=n></canvas><script>
        const near = (a, b) => Math.abs(a - b) < 1e-9;
        const same = (x, y, p) => near(df.clouds(x, y, 3, p), df.clouds(x + 4, y, 3, p));
        if (!same(0.3, 0.7, 4) || !same(1.3, 5.7, [4, 0])) console.error("a seam");
        if (near(df.clouds(0.3, 0.7, 3), df.clouds(4.3, 0.7, 3))) console.error("no variety");
        df.normals(df.paint(c, () => 0.5), n);
        if (n.getContext("2d").getImageData(5, 5, 1, 1).data.join() !== "128,128,255,255"
            && n.getContext("2d").getImageData(5, 5, 1, 1).data.join() !== "127,127,255,255") {
          console.error("not flat " + n.getContext("2d").getImageData(5, 5, 1, 1).data.join());
        }
        window.soundtrack = async (ctx, seconds) => {
          const S = df.sound, out = S.master(ctx);
          await S.cues(ctx, [
            [1, "impact-heavy"], [1.6, "impact-heavy", { room: 0.3, reverse: true }],
            [3, "riser", { until: 2.94 }],
            [4, "blade-cut", { before: 0.1, low: 6000, pan: -1, panTo: 1 }],
          ], out);
          await S.load(ctx, "music-battle", "bed-rain");
          const tune = S.song(ctx, "music-battle", { start: 4, seconds: 7, bar: 2, db: -10 }, out);
          S.duck(tune, [5, 5.2, 7], { db: -12 });
          S.song(ctx, "bed-rain", { start: 4, seconds: 8 }, out);
          const bar = tune.bars[1] - tune.bars[0];
          if (Math.abs(bar - 240 / 165) > 1e-6 || tune.beats.length < 18) console.error("no bars");
          const hall = S.room(ctx, {}, S.drive(ctx, 2, out));
          for (const layer of ["tone", "air", "sub"]) S[layer](ctx, 0.2, { volume: 0.05 }, hall);
          for (const [wrong, said] of [
            [() => S.load(ctx, "impact-heavi"), "impact-heavy"],
            [() => S.play(ctx, 0, "braam"), "load"],
            [() => S.impact(ctx, 0), "impact-heavy"],
          ]) {
            let complaint = "";
            try { await wrong(); } catch (e) { complaint = e.message; }
            if (!complaint.includes(said)) console.error(`no word of ${said}: ${complaint}`);
          }
        };</script>""",
        encoding="utf-8",
    )
    said, _ = call(media, "media_render", page="kit.html", out="kit.wav", seconds=12)
    assert "the page reported" not in said, said
