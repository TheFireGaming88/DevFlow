"""The web UI's scripts: served, in order, in two languages, and never parsing text as HTML."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import devflow
from devflow.domain import enums
from devflow.web.app import STATIC_DIR
from tests.integration.test_web import client_factory  # noqa: F401

UNSAFE = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function")
NODE_TIMEOUT = 240  # starting Node.js took more than a minute on a busy Windows machine
SCRIPTS = sorted(p.name for p in STATIC_DIR.glob("*.js"))
# Keys put together from a fixed start and a value of the server or a small list.
BUILT = (
    "programs.",
    "mode.",
    "advice.",
    *("enum.", "tool.", "check.", "app.", "example.", "usage.", "nav.", "view.", "connection."),
    *("setup.", "theme.to_", "system."),
)


def _source(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


def _texts() -> dict[str, list[str]]:
    table = re.search(r"^const TEXTS = (\{.*?^\});", _source("i18n.js"), re.S | re.M)
    assert table, "i18n.js keeps its texts in a JSON object named TEXTS"

    def once(pairs: list[tuple[str, list[str]]]) -> dict[str, list[str]]:
        keys = [k for k, _ in pairs]
        assert len(keys) == len(set(keys)), [k for k in keys if keys.count(k) > 1]
        return dict(pairs)

    found: dict[str, list[str]] = json.loads(table[1], object_pairs_hook=once)
    return found


def test_page_loads_its_scripts_in_order(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    client, _, _ = client_factory("")
    page = client.get("/").text
    loaded = re.findall(r'<script src="/static/([\w.]+)"></script>', page)
    assert sorted(loaded) == SCRIPTS
    # The theme is set before the first paint: its script comes before the style sheet.
    assert page.index("/static/prefs.js") < page.index("/static/style.css") < page.index("<body")
    assert loaded.index("i18n.js") < loaded.index("core.js")
    assert loaded.index("markdown.js") < loaded.index("chat.js")
    assert loaded[-1] == "app.js"
    for name in [*loaded, "style.css", "icon.svg"]:
        assert client.get(f"/static/{name}").status_code == 200, name


def test_page_needs_nothing_from_outside_and_no_inline_code() -> None:
    page = _source("index.html")
    assert not re.findall(r'(?:src|href)="https?://', page)
    assert not re.findall(r"<script>|<style|\sstyle=|\son\w+=", page)
    assert not re.findall(r"@import|url\(", _source("style.css"))


@pytest.mark.parametrize("name", SCRIPTS)
def test_scripts_build_dom_nodes_only(name: str) -> None:
    source = _source(name)
    assert not [u for u in UNSAFE if u in source]


# Just enough of a page for markdown.js, writing its nodes back as readable tags.
RENDER = """
const node = (tag) => ({ tag, kids: [], append(...k) { this.kids.push(...k); } });
globalThis.window = {};
globalThis.document = { createElement: node, createTextNode: (text) => ({ text }) };
require(process.argv[1]);
const show = (n) => (n.text !== undefined ? n.text
  : `<${n.tag}${n.href ? ` ${n.href}` : ""}>${n.kids.map(show).join("")}</${n.tag}>`);
const cases = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(cases.map((c) => window.renderMarkdown(c).map(show).join(""))));
"""
MARKDOWN = {
    "**bold** and `code`": "<p><strong>bold</strong> and <code>code</code></p>",
    "[docs](https://a.b/c)": "<p><a https://a.b/c>docs</a></p>",
    "[no](javascript:alert(1)) <b>": "<p>[no](javascript:alert(1)) <b></p>",
    "Turn on *Enable Studio Access to API Services*.": (
        "<p>Turn on <em>Enable Studio Access to API Services</em>.</p>"
    ),
    "*uno*, (*due*) e *è così*": "<p><em>uno</em>, (<em>due</em>) e <em>è così</em></p>",
    "*use `a*b` here*": "<p><em>use <code>a*b</code> here</em></p>",
    "**bold** then *soft*": "<p><strong>bold</strong> then <em>soft</em></p>",
    "2 * 3 * 4": "<p>2 * 3 * 4</p>",
    "a*b*c and 2*3*4": "<p>a*b*c and 2*3*4</p>",
    "*.lua,*.txt and src/*/x/*": "<p>*.lua,*.txt and src/*/x/*</p>",
    "`*code*`": "<p><code>*code*</code></p>",
    "* one\n* *two*": "<ul><li>one</li><li><em>two</em></li></ul>",
    "a lone * star\nand *another": "<p>a lone * star<br></br>and *another</p>",
}


def test_message_links_are_made_only_for_web_addresses() -> None:
    assert "https?:\\/\\/" in _source("markdown.js")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the script")
def test_markdown_becomes_the_expected_elements() -> None:
    run = subprocess.run(
        [str(shutil.which("node")), "-e", RENDER, str(STATIC_DIR / "markdown.js")],
        input=json.dumps(list(MARKDOWN)),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=NODE_TIMEOUT,
        check=True,
    )
    assert dict(zip(MARKDOWN, json.loads(run.stdout), strict=True)) == MARKDOWN


def test_every_text_exists_in_both_languages() -> None:
    texts = _texts()
    for key, pair in texts.items():
        assert len(pair) == 2 and all(isinstance(p, str) and p.strip() for p in pair), key
        english, italian = pair
        assert set(re.findall(r"\{(\w+)\}", english)) == set(re.findall(r"\{(\w+)\}", italian)), key
        assert "\u2014" not in english + italian, key  # no em-dashes in the interface
    for key in [k for k in texts if k.endswith(".one")]:
        assert key.removesuffix(".one") + ".other" in texts


def test_every_text_the_page_uses_exists_and_none_is_left_over() -> None:
    texts = _texts()
    page = _source("index.html")
    code = "\n".join(_source(n) for n in SCRIPTS if n != "i18n.js")
    used = set(re.findall(r'data-i18n(?:-\w+)?="([^"]+)"', page))
    used |= set(re.findall(r'\bt\(\s*"([^"]+)"', code))
    for choice in re.findall(r'\bt\([^"()]*\? "([^"]+)" : "([^"]+)"', code):
        used |= set(choice)
    for key in re.findall(r'\btn\(\s*"([^"]+)"', code):
        used |= {f"{key}.one", f"{key}.other"}
    assert not sorted(used - set(texts))
    named = set(re.findall(r'"([a-z_]+\.[\w.]+)"', code))
    unused = [k for k in texts if k not in used | named and not k.startswith(BUILT)]
    assert not unused


@pytest.mark.parametrize(
    ("group", "values"),
    [
        ("task", enums.TaskState),
        ("category", enums.ActionCategory),
        ("scope", enums.Scope),
        ("validation", enums.ValidationStatus),
        ("cap", enums.CapabilityStatus),
        ("policy", ["ask", "read", "all"]),
        ("level", ["ok", "warning", "problem"]),
    ],
)
def test_server_values_have_a_label(group: str, values: list[str]) -> None:
    texts = _texts()
    assert not [v for v in values if f"enum.{group}.{v}" not in texts]


def _server_texts() -> dict[str, str]:
    table = re.search(r"^const SERVER_TEXTS_IT = (\{.*?^\});", _source("i18n.js"), re.S | re.M)
    assert table
    found: dict[str, str] = json.loads(table[1])
    return found


def test_translated_server_texts_are_still_what_the_server_says() -> None:
    said: set[str] = set()
    for file in Path(devflow.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                said.add(node.value)
    for text in _server_texts():
        # A value in the middle ("claude-cli", "this exact command") splits the sentence.
        parts = [p for p in re.split(r"claude-cli|this exact command", text) if p.strip()]
        for part in parts:
            assert any(part in s for s in said), text


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the script")
def test_devflows_own_lines_are_translated_and_claudes_are_not() -> None:
    script = (
        "const fs = require('fs'), vm = require('vm');"
        "const box = { Prefs: { language: () => 'it' }, document: {}, out: '' };"
        "vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8')"
        " + ';out = serverMessage(text);',"
        " Object.assign(box, { text: fs.readFileSync(0, 'utf8') }));"
        "process.stdout.write(box.out);"
    )

    def shown(text: str) -> str:
        return subprocess.run(
            [str(shutil.which("node")), "-e", script, str(STATIC_DIR / "i18n.js")],
            input=text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=NODE_TIMEOUT,
            check=True,
        ).stdout

    from devflow.mcp.client import probe
    from devflow.mcp.maya_port import MayaError
    from devflow.mcp.maya_port import run as run_in_maya
    from devflow.runtimes import claude_cli

    with pytest.raises(MayaError) as closed:
        run_in_maya("result = 1", port=9)
    missing = str(probe({"command": "no-such-program-here"}).error)
    ended = str(probe({"command": sys.executable, "args": ["-c", "raise SystemExit(3)"]}).error)
    nobody = str(probe({"type": "http", "url": "http://127.0.0.1:9/mcp"}).error)
    for source, italian in [
        (str(closed.value), "Maya non risponde su 127.0.0.1:9. Apri Maya"),
        (missing, "no-such-program-here non si trova"),
        (ended, "Il programma si è chiuso (codice 3)."),
        (nobody, "Nessuno risponde su http://127.0.0.1:9/mcp"),
        (claude_cli.SIGN_IN_AGAIN, "Claude Code non ha più l'accesso"),
        (claude_cli.PLAN_LIMIT, "Hai raggiunto il limite"),
        (
            "Claude Code said: You've hit your session limit · resets 3:45pm",
            "Limite raggiunto: sessione di 5 ore, si azzera: 3:45pm.",
        ),
    ]:
        assert shown(source).startswith(italian), source
    assert "import maya.cmds as cmds" in shown(str(closed.value))
    assert shown("Cancelled.") == "Annullata."
    assert shown("The task failed: run exceeded its timeout") == (
        "L'attività non è riuscita: ha superato il tempo massimo"
    )
    assert shown("Done: I wrote `a.lua`.\n\nNext step?") == "Done: I wrote `a.lua`.\n\nNext step?"
