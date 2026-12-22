"""Build the downloadable release: ``python packaging/build_release.py [--output dist]``.

Needs ``pip install -e ".[release]"``. Makes the wheel and ``DevFlow-<version>.zip`` with
the wheel, the installers, the guides as HTML and the example workflows, then checks that
the ZIP holds what an installation needs.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
GUIDES = {"GUIDA.html": "docs/guida-installazione.md", "GUIDE.html": "docs/install.md"}
INSTALLERS = ("Install DevFlow.cmd", "install.ps1", "uninstall.ps1", "install.sh")
CRLF = {".cmd", ".ps1"}
STYLE = """body{font:16px/1.55 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;
color:#1c2230;background:#fff}code,pre{font-family:ui-monospace,Consolas,monospace;font-size:.9em}
pre{background:#f3f5f8;padding:.7rem;border-radius:6px;overflow:auto}table{border-collapse:collapse}
td,th{border:1px solid #cdd3dd;padding:.35rem .6rem;text-align:left}h1,h2{line-height:1.2}"""


def guide(source: Path, language: str) -> str:
    text = source.read_text(encoding="utf-8")
    title = text.splitlines()[0].lstrip("# ")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    return (
        f'<!doctype html><html lang="{language}"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width">'
        f"<title>{title}</title><style>{STYLE}</style><body>{body}</body></html>\n"
    )


def build(output: Path) -> Path:
    output.mkdir(parents=True, exist_ok=True)
    before = set(output.glob("devflow-*.whl"))
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--outdir", str(output), str(ROOT)], check=True
    )
    wheels = sorted(output.glob("devflow-*.whl"), key=lambda p: p.stat().st_mtime)
    wheel = next(iter(set(wheels) - before), wheels[-1])
    version = wheel.name.split("-")[1]
    folder = f"DevFlow-{version}"
    target = output / f"{folder}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(wheel, f"{folder}/{wheel.name}")
        for name in INSTALLERS:
            data = (ROOT / "packaging" / name).read_bytes().replace(b"\r\n", b"\n")
            if Path(name).suffix in CRLF:
                data = data.replace(b"\n", b"\r\n")
            info = zipfile.ZipInfo(f"{folder}/{name}")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if name.endswith(".sh") else 0o644) << 16
            archive.writestr(info, data)
        for name, source in GUIDES.items():
            language = "it" if name == "GUIDA.html" else "en"
            archive.writestr(f"{folder}/{name}", guide(ROOT / source, language))
        archive.write(ROOT / "CHANGELOG.md", f"{folder}/CHANGELOG.md")
        for path in sorted((ROOT / "examples").rglob("*.yaml")):
            archive.write(path, f"{folder}/{path.relative_to(ROOT).as_posix()}")
    check(target, wheel)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (output / f"{target.name}.sha256").write_text(f"{digest}  {target.name}\n", encoding="ascii")
    print(f"{target} ({target.stat().st_size // 1024} KB)\nsha256 {digest}")
    return target


def check(target: Path, wheel: Path) -> None:
    source = ROOT / "src" / "devflow"
    with zipfile.ZipFile(wheel) as archive:
        inside = set(archive.namelist())
    wanted = {
        f"devflow/{p.relative_to(source).as_posix()}"
        for p in source.rglob("*")
        if p.is_file() and p.suffix in {".py", ".sql", ".js", ".css", ".html"}
    }
    missing = sorted(wanted - inside)
    if missing:
        raise SystemExit(f"the wheel lacks {', '.join(missing)}")
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise SystemExit(f"{target} is damaged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    build(parser.parse_args().output.resolve())
