"""Reading the Markdown files of a conversation: which may be read, and which a task wrote."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from devflow.orchestrator.changes import snapshot
from devflow.web import documents
from devflow.web.app import STATIC_DIR
from tests.integration.test_web import H, _wait_task, client_factory  # noqa: F401

NODE_TIMEOUT = 240


@pytest.fixture
def chat(client_factory, tmp_path: Path):  # type: ignore[no-untyped-def]  # noqa: F811
    client, runs, ctx = client_factory("structured_success.jsonl")
    project = tmp_path / "game"
    (project / "docs").mkdir(parents=True)
    (project / "README.md").write_text("# Game\n", "utf-8")
    (project / "docs" / "Plan.markdown").write_text("plan\n", "utf-8")
    (project / "secret.env").write_text("KEY=1", "utf-8")
    (tmp_path / "outside.md").write_text("not yours", "utf-8")
    client.post("/api/projects", json={"name": "game", "path": str(project)}, headers=H)
    conv = client.post("/api/conversations", json={"project": "game"}, headers=H).json()
    return client, runs, ctx, project, conv["id"]


def _read(client: Any, conv: str, path: str, **params: str) -> Any:
    return client.get(f"/api/conversations/{conv}/document", params={"path": path, **params})


def test_a_markdown_file_of_the_project_is_read(chat) -> None:  # type: ignore[no-untyped-def]
    client, _, _, project, conv = chat
    for path in (
        "README.md",
        "docs/Plan.markdown",
        "docs\\Plan.markdown",
        "docs/../README.md",
        str(project / "README.md"),
    ):
        r = _read(client, conv, path)
        assert r.status_code == 200, path
    doc = _read(client, conv, "docs\\Plan.markdown").json()
    assert doc["name"] == "Plan.markdown" and doc["relative"] == "docs/Plan.markdown"
    assert doc["text"] == "plan\n" and not doc["truncated"]
    again = _read(client, conv, doc["path"], known=doc["version"]).json()
    assert again == {"unchanged": True}
    (project / "docs" / "Plan.markdown").write_bytes(b"a longer plan\r\n")
    longer = _read(client, conv, doc["path"], known=doc["version"]).json()
    assert longer["text"] == "a longer plan\n"  # the line ends of Windows do not count


@pytest.mark.parametrize(
    "path",
    [
        "../outside.md",
        "docs/../../outside.md",
        "..\\outside.md",
        "{tmp}/outside.md",
        "secret.env",
        "secret.env\0.md",
        "docs",
        "missing.md",
        "",
        "//server/share/a.md",
        "\\\\server\\share\\a.md",
        "C:\\Windows\\a.md",
    ],
)
def test_nothing_else_can_be_read(chat, path: str) -> None:  # type: ignore[no-untyped-def]
    client, _, _, project, conv = chat
    path = path.replace("{tmp}", str(project.parent))
    assert _read(client, conv, path).status_code == 404


def test_links_on_disk_do_not_lead_outside(chat) -> None:  # type: ignore[no-untyped-def]
    client, _, _, project, conv = chat
    try:
        (project / "out.md").symlink_to(project.parent / "outside.md")
        (project / "env.md").symlink_to(project / "secret.env")
        (project / "up").symlink_to(project.parent, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links need a permission here")
    for path in ("out.md", "env.md", "up/outside.md"):
        assert _read(client, conv, path).status_code == 404, path


def test_long_and_oddly_encoded_files(chat, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    client, _, _, project, conv = chat
    (project / "odd.md").write_bytes(b"\xef\xbb\xbfcaf\xe9")
    assert _read(client, conv, "odd.md").json()["text"] == "caf\ufffd"
    monkeypatch.setattr(documents, "MAX_BYTES", 4)
    (project / "long.md").write_text("123456789", "utf-8")
    doc = _read(client, conv, "long.md").json()
    assert doc["text"] == "1234" and doc["truncated"]


def test_the_same_rules_guard_the_endpoint(chat) -> None:  # type: ignore[no-untyped-def]
    client, _, _, _, conv = chat
    url = f"/api/conversations/{conv}/document"
    host = {"host": "evil.example"}
    assert client.get(url, params={"path": "README.md"}, headers=host).status_code == 421
    assert client.post(f"{url}/folder?path=README.md").status_code == 403
    assert _read(client, "conv_nothing", "README.md").status_code == 404


def test_names_pictures_and_the_folder(chat, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    client, _, _, project, conv = chat
    names = ["README.md", "Plan.markdown", "NOTES.md", "../outside.md", "docs\\Plan.markdown"]
    found = client.get(f"/api/conversations/{conv}/documents", params={"name": names}).json()
    assert set(found) == {"README.md", "Plan.markdown", "docs\\Plan.markdown"}
    assert Path(found["Plan.markdown"]) == (project / "docs" / "Plan.markdown").resolve()
    (project / "docs" / "README.md").write_text("x", "utf-8")
    (project / "docs" / "two.md").write_text("x", "utf-8")
    (project / "two.md.bak").write_text("x", "utf-8")
    (project / "node_modules" / "p").mkdir(parents=True)
    (project / "node_modules" / "p" / "dep.md").write_text("x", "utf-8")
    found = client.get(
        f"/api/conversations/{conv}/documents", params={"name": ["two.md", "dep.md", "Two.MD"]}
    ).json()
    assert "dep.md" not in found and Path(found["two.md"]).parent.name == "docs"

    (project / "a.png").write_bytes(b"\x89PNG")
    (project / "a.svg").write_text("<svg onload='alert(1)'/>", "utf-8")
    picture = f"/api/conversations/{conv}/document/picture"
    r = client.get(picture, params={"path": "a.png"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff"
    for path in ("a.svg", "secret.env", "README.md", "../a.png"):
        assert client.get(picture, params={"path": path}).status_code == 404, path

    opened: list[Path] = []
    monkeypatch.setattr(documents, "open_folder", opened.append)
    url = f"/api/conversations/{conv}/document/folder"
    assert client.post(url, params={"path": "docs/Plan.markdown"}, headers=H).status_code == 200
    assert client.post(url, params={"path": "../outside.md"}, headers=H).status_code == 404
    assert opened == [(project / "docs").resolve()]


def test_a_conversation_without_a_project_reads_its_own_folder(chat) -> None:  # type: ignore[no-untyped-def]
    client, _, ctx, project, _ = chat
    conv = client.post("/api/conversations", json={}, headers=H).json()["id"]
    assert _read(client, conv, "README.md").status_code == 404
    own = ctx.runner.own_folders / conv
    own.mkdir(parents=True)
    (own / "a.md").write_text("mine", "utf-8")
    assert _read(client, conv, "a.md").json()["text"] == "mine"
    assert _read(client, conv, str(project / "README.md")).status_code == 404


def _call(ctx: Any, task: str, key: str, tool: str, path: Path, said: str, **more: Any) -> None:
    use = {"tool_use_id": key, "name": tool, "input": {"file_path": str(path)}}
    ctx.tasks.add_event(task, "runtime.tool_use", use)
    result = {"tool_use_id": key, "content": said, **more}
    ctx.tasks.add_event(task, "runtime.tool_result", result)


def test_the_files_a_task_wrote_are_listed(chat) -> None:  # type: ignore[no-untyped-def]
    client, runs, ctx, project, conv = chat
    task = client.post(
        f"/api/conversations/{conv}/messages", json={"text": "Write the docs"}, headers=H
    ).json()["task"]["id"]
    _wait_task(client, runs, task)
    plan, readme = project / "docs" / "Plan.markdown", project / "README.md"
    _call(ctx, task, "a", "Write", plan, "File created successfully at: x")
    _call(ctx, task, "b", "Edit", plan, "The file has been updated")
    _call(ctx, task, "c", "MultiEdit", readme, "The file has been updated")
    _call(ctx, task, "d", "Write", project / "no.md", "denied", is_error=True)
    _call(ctx, task, "e", "Write", project.parent / "outside.md", "File created")
    _call(ctx, task, "f", "Read", project / "docs" / "Plan.markdown", "text")
    wanted = [("Plan.markdown", "docs", "new"), ("README.md", ".", "changed")]
    listed = client.get(f"/api/tasks/{task}/documents").json()
    assert [(d["name"], d["folder"], d["state"]) for d in listed] == wanted
    messages = client.get(f"/api/conversations/{conv}").json()["messages"]
    assert messages[-1]["documents"] == listed
    plan.unlink()  # a file that is gone has nothing to read
    assert [d["name"] for d in client.get(f"/api/tasks/{task}/documents").json()] == ["README.md"]


def test_files_written_otherwise_come_from_the_copies(chat) -> None:  # type: ignore[no-untyped-def]
    client, _, ctx, project, conv = chat
    task = ctx.chat.submit(conv, "Write notes", runtime="claude-cli").task.id
    snapshot(ctx.tasks, task, project, "before")
    (project / "NOTES.md").write_text("by a command", "utf-8")
    (project / "README.md").write_text("# Changed\n", "utf-8")
    snapshot(ctx.tasks, task, project, "after")
    ctx.chat.cancel(task, "enough")
    listed = client.get(f"/api/tasks/{task}/documents").json()
    assert {(d["name"], d["state"]) for d in listed} == {
        ("NOTES.md", "new"),
        ("README.md", "changed"),
    }


# A page that only remembers what is made, to see what a hostile file turns into.
RENDER = """
const node = (tag) => ({ tag, tagName: tag.toUpperCase(), childNodes: [], dataset: {},
  append(...k) { this.childNodes.push(...k); },
  get textContent() { return this.childNodes.map((c) => c.textContent).join(""); } });
globalThis.window = {};
globalThis.document = { createElement: node, createTextNode: (t) => ({ textContent: t }) };
require(process.argv[1]);
const made = [];
const walk = (n) => {
  if (!n.tag) return n.textContent;
  const { tag, tagName, childNodes, dataset, textContent, append, ...set } = n;
  made.push({ tag, ...set });
  return `<${tag}>${childNodes.map(walk).join("")}</${tag}>`;
};
const doc = {
  link: (target, kids) => /\\.md$/.test(target) && !/^[a-z]{2,}:/i.test(target)
    ? Object.assign(node("button"), { childNodes: kids }) : null,
  image: () => null,
};
const source = require("fs").readFileSync(0, "utf8");
const text = window.renderMarkdown(source, doc).map(walk).join("\\n");
console.log(JSON.stringify({ text, made }));
"""
HOSTILE = """---
title: x
---
# <script>alert(1)</script>
<img src=x onerror=alert(1)> <svg onload=alert(1)></svg> <iframe src=//evil>
[a](javascript:alert(1)) [b](JaVaScRiPt:alert(1) "t") [c](data:text/html,x) [d](vbscript:x)
![e](javascript:alert(1)) <javascript:alert(1)> [f](<javascript:alert(1)>)
[g](https://ok.example/a_(b)) [h](other.md) [i](javascript:x.md)
<!-- hidden -->
- [x] done
  - inner <b onclick=1>
    > quoted **bold** ~~gone~~
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the script")
def test_a_hostile_file_stays_text() -> None:
    run = subprocess.run(
        [str(shutil.which("node")), "-e", RENDER, str(STATIC_DIR / "markdown.js")],
        input=HOSTILE,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=NODE_TIMEOUT,
        check=True,
    )
    out = json.loads(run.stdout)
    allowed = {
        *("h1", "p", "br", "pre", "code", "a", "button", "ul", "li", "input"),
        *("blockquote", "strong", "del"),
    }
    assert {m["tag"] for m in out["made"]} <= allowed
    assert not [k for m in out["made"] for k in m if k.startswith("on") or k == "src"]
    hrefs = [m["href"] for m in out["made"] if "href" in m]
    assert hrefs == ["https://ok.example/a_(b)"]
    assert "<script>alert(1)</script>" in out["text"] and "hidden" not in out["text"]
    assert "[a](javascript:alert(1))" in out["text"]
    assert "<button>h</button>" in out["text"] and "<del>gone</del>" in out["text"]
    assert "<li><input></input>done<ul><li>inner" in out["text"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the script")
def test_a_broken_file_is_still_rendered() -> None:
    odd = "```\nopen\n" + "> " * 40 + "deep\n" + "[" * 30000 + "\n<!-- never closed\n"
    for text in (odd, "- \n-\n1) a\n\n\n2) b\n|x|\n~~~~\n~~~\n~~~~\n"):
        subprocess.run(
            [str(shutil.which("node")), "-e", RENDER, str(STATIC_DIR / "markdown.js")],
            input=text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=NODE_TIMEOUT,
            check=True,
        )
