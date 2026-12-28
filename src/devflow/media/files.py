"""Which files the media tools may read and write, and the server a page gets them from."""

from __future__ import annotations

import contextlib
import mimetypes
import re
import secrets
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from devflow.errors import DevFlowError

PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif")
VIDEOS = (".mp4", ".webm", ".mov")
SOUNDS = (".wav", ".mp3", ".ogg", ".m4a")
PAPER = ".pdf"
MADE = (*PICTURES, *VIDEOS, *SOUNDS)
WATCHED = (*VIDEOS, ".mkv", ".avi", ".m4v", ".gif", *SOUNDS, ".flac", ".aac", ".opus")
_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".glb": "model/gltf-binary",
    ".woff2": "font/woff2",
    ".wasm": "application/wasm",
    ".webp": "image/webp",
}


class Places:
    """The project's folder, where files are made, and folders that are only read."""

    def __init__(self, root: Path, *also: Path) -> None:
        self.root = root.resolve()
        self.also = [p.resolve() for p in also]

    def source(self, name: object) -> Path:
        if not isinstance(name, str) or not name.strip():
            raise DevFlowError("name the file")
        path = (self.root / name).resolve()
        if not any(path.is_relative_to(p) for p in (self.root, *self.also)) or _hidden(
            path, self.root
        ):
            raise DevFlowError(f"{name} is outside the project; copy it into the project first")
        if not path.is_file():
            raise DevFlowError(f"there is no file {name} in {self.root}")
        return path

    def target(self, name: object, kinds: tuple[str, ...] = MADE) -> Path:
        if not isinstance(name, str) or not name.strip():
            raise DevFlowError("say in `out` which file to make, such as media/trailer.mp4")
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root) or _hidden(path, self.root):
            raise DevFlowError(f"{name} is outside the project; choose a place inside it")
        if path.suffix.lower() not in kinds:
            raise DevFlowError(f"`out` must end with one of {', '.join(kinds)}")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def named(self, path: Path) -> str:
        return (
            path.relative_to(self.root).as_posix() if path.is_relative_to(self.root) else str(path)
        )


def _hidden(path: Path, root: Path) -> bool:
    """``.env``, ``.git`` and their like are nobody's material for a video."""
    return path.is_relative_to(root) and any(
        part.startswith(".") for part in path.relative_to(root).parts
    )


# The figure of motion.js, which a page asks for under devflow/figure/.
FIGURE = Path(__file__).parent / "figure"
FACES = ("calm", "shout", "hurt", "blink")
FIGURE_FILES = (
    "figure.obj",
    "figure.mtl",
    "figure.json",
    "figure.png",
    *(f"{f}.png" for f in FACES),
)


# The library that came with DevFlow, for every page under devflow/library/<item>/<file>, also
# from the folder the page is in: <script src="devflow/library/effect-kit/pages/show.js">.
LIBRARY = Path(__file__).parent.parent / "repertoire" / "library"
# The pictures of the repertoire, as devflow/pictures/<file>: a document can show them.
PICTURES_OF_STYLES = Path(__file__).parent.parent / "web" / "static" / "styles"


def _shipped(name: str) -> Path | None:
    """The file of DevFlow itself that a page asks for, if it is one."""
    own = name.removeprefix("devflow/figure/")
    if own != name:
        return FIGURE / own if own in FIGURE_FILES else None
    for ours, folder in (
        ("/devflow/library/", LIBRARY),
        ("/devflow/pictures/", PICTURES_OF_STYLES),
    ):
        _, found, own = f"/{name}".partition(ours)
        path = (folder / own).resolve()
        if found and path.is_relative_to(folder.resolve()):
            return path
    return None


@contextlib.contextmanager
def served(places: Places) -> Iterator[str]:
    """The address of a server for the project's files, for as long as a page needs it.

    A page opened as a file could read every file of the computer; one that comes from here
    gets the project, what DevFlow brings along, and nothing else. The address holds a secret,
    so that no other program or web page of this computer can use it."""
    secret = secrets.token_urlsafe(16)

    class Files(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            name = unquote(urlsplit(self.path).path)
            try:
                if not name.startswith(f"/{secret}/"):
                    raise DevFlowError("not here")
                asked_for = name.removeprefix(f"/{secret}/")
                path = _shipped(asked_for) or places.source(asked_for)
                size = path.stat().st_size
            except (DevFlowError, OSError):
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            start, end = 0, size - 1
            asked = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
            if asked:  # a video is read from the moment it is moved to
                start = min(int(asked[1]), size)
                end = min(int(asked[2] or end), size - 1)
            self.send_response(206 if asked else 200)
            kind = _TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0]
            self.send_header("Content-Type", kind or "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(max(end - start + 1, 0)))
            if asked:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with contextlib.suppress(OSError), path.open("rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0 and (chunk := fh.read(min(left, 1 << 16))):
                    self.wfile.write(chunk)
                    left -= len(chunk)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Files)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="devflow-page-files", daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/{secret}/"
    finally:
        server.shutdown()
        server.server_close()


def address(base: str, places: Places, page: Path) -> str:
    return base + quote(places.named(page))
