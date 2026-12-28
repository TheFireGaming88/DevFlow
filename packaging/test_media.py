"""The media tools of an installed DevFlow, spoken to as Claude Code does.

``python packaging/test_media.py FOLDER DEVFLOW-COMMAND...`` fetches FFmpeg as DevFlow
does, draws a picture and a short video with sound, lets the program watch and listen to
it (it fetches the listening tools itself), and looks for the files that the program needs
beside its code. This Python needs the devflow package too.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from devflow.media import tools

PAGE = """<!doctype html><meta charset=utf-8>
<style>body{margin:0;background:rgb(200,30,60)}h1{font:900 90px sans-serif;color:#fff}</style>
<h1 id=t>DevFlow</h1>
<script>
const turn = () => {
  t.style.opacity = df.span(performance.now() / 1000, 0, 0.5);
  requestAnimationFrame(turn);
};
turn();
window.soundtrack = (ctx) => df.sound.cues(ctx, [[0.2, "impact-heavy"]]);
</script>"""
NEEDED = (
    "devflow/media/clock.js",
    "devflow/media/kit.js",
    "devflow/media/drawn.js",
    "devflow/media/stage.js",
    "devflow/media/motion.js",
    *(
        f"devflow/media/figure/{file}"
        for file in ("figure.obj", "figure.mtl", "figure.png", "figure.json", "shout.png")
    ),
    "devflow/guides/devflow-3d-modeling/styles.md",
    "devflow/guides/devflow-3d-modeling/ram.md",
    "devflow/guides/devflow-game-ui/styles.md",
    "devflow/mcp/maya_shapes.py",
    "devflow/skills/maya_commands.txt",
    *(
        f"devflow/repertoire/catalogue/{kind}.json"
        for kind in ("model", "vfx", "animation", "world", "ui", "sound")
    ),
    "devflow/repertoire/library/anime-ink-warrior/model.py",
    "devflow/repertoire/library/clip-player/Director.luau",
    "devflow/repertoire/library/clip-player/scenes/clash.json",
    "devflow/repertoire/library/effect-kit/meshes.py",
    "devflow/repertoire/library/effect-kit/EffectPlayer.luau",
    "devflow/repertoire/library/effect-kit/fx/Slash.obj",
    "devflow/repertoire/library/sound-kit/sounds.json",
    "devflow/repertoire/library/sound-kit/more.json",
    "devflow/repertoire/library/sound-kit/SoundKit.luau",
    "devflow/repertoire/library/sound-kit/impacts/impact-heavy-1.ogg",
    "devflow/repertoire/library/sound-kit-music/music.json",
    "devflow/repertoire/library/sound-kit-music/music/music-epic.ogg",
    "devflow/web/static/styles/sound-epic.mp3",
    "devflow/repertoire/library/ui-kit/UiKit.luau",
    "devflow/repertoire/library/ui-kit/pages/fonts.css",
    "devflow/repertoire/library/ui-kit/textures/shapes.png",
    "devflow/repertoire/library/world-kit/WorldKit.luau",
    "devflow/web/static/styles/model-anime-ink.jpg",
    "devflow/media/document.css",
    *(
        f"devflow/guides/devflow-{name}/SKILL.md"
        for name in (
            "3d-modeling",
            "animation",
            "blender-to-maya",
            "code-craft",
            "game-ui",
            "image-design",
            "sound-design",
            "vfx",
            "video-director",
            "watching",
            "worlds",
        )
    ),
)


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # type: ignore[union-attr]  # bars on a cp1252 console
    folder, command = Path(sys.argv[1]).resolve(), sys.argv[2:]
    program = Path(command[0])
    inside = program.parent / "_internal"
    if inside.is_dir():
        missing = [n for n in NEEDED if not (inside / n).is_file()]
        if missing:
            raise SystemExit(f"not in the program: {missing}")
    home = folder / "home"
    (folder / "media").mkdir(parents=True)
    env = {**os.environ, "DEVFLOW_HOME": str(home), "DEVFLOW_MEDIA_ASK": "0"}
    subprocess.run([*command, "init"], env=env, check=True)
    print("FFmpeg:", tools.install_ffmpeg(home, threading.Event()), flush=True)
    (home / tools.FOLDER / tools.AGREED).touch()  # as after the user's yes
    (folder / "media" / "page.html").write_text(PAGE, encoding="utf-8")
    server = subprocess.Popen(
        [*command, "mcp-server", "media", "--folder", str(folder)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        env=env,
    )
    limit = threading.Timer(400, server.kill)
    limit.daemon = True  # a failure must not wait for it
    limit.start()
    assert server.stdin and server.stdout
    ids = iter(range(1, 99))

    def ask(method: str, params: dict[str, Any]) -> dict[str, Any]:
        wanted = next(ids)
        line = {"jsonrpc": "2.0", "id": wanted, "method": method, "params": params}
        server.stdin.write(json.dumps(line) + "\n")  # type: ignore[union-attr]
        server.stdin.flush()  # type: ignore[union-attr]
        for answer in server.stdout:  # type: ignore[union-attr]
            got = json.loads(answer)
            if got.get("id") == wanted and "method" not in got:
                return dict(got.get("result") or {"isError": True, "content": [got]})
        raise SystemExit("the server ended")

    def make(**arguments: Any) -> None:
        result = ask("tools/call", {"name": "media_render", "arguments": arguments})
        said = [c.get("text") or c.get("type") or c for c in result["content"]]
        print(arguments["out"], said, flush=True)
        made = folder / arguments["out"]
        if result.get("isError") or not made.is_file() or made.stat().st_size < 2000:
            raise SystemExit("it was not made")

    try:
        ask(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )
        page = "media/page.html"
        make(page=page, out="media/cover.png", width=640, height=360, at=1)
        make(page=page, out="media/clip.mp4", width=640, height=360, seconds=1)
        watch = {"file": "media/clip.mp4", "words": True}
        result = ask("tools/call", {"name": "media_watch", "arguments": watch})
        said = "\n".join(c.get("text", "") for c in result["content"])
        print(said, flush=True)
        if result.get("isError") or "heard 0.0-1.0 s:" not in said or "did not work" in said:
            raise SystemExit("it was not watched")
    finally:
        server.kill()
    print("== media: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
