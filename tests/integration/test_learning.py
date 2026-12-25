"""Styles, the library and what the user says, from one message to the next."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import initialize
from devflow.domain.enums import KnowledgeStatus
from devflow.experience import service as experience_service
from devflow.experience.service import RATING
from devflow.repertoire import styles as styles_mod
from devflow.repertoire.library import KINDS as ITEM_KINDS
from devflow.repertoire.library import Item, Library
from devflow.repertoire.styles import KINDS, Styles
from devflow.web.app import STATIC_DIR, create_app
from tests.conftest import FakeClaude
from tests.integration.test_best_result import Bench, answer, option, servers_of
from tests.integration.test_web import H
from tests.unit.test_repertoire_styles import style

MAKE = {
    "language": "it",
    "kind": "make",
    "english": "Make a sword in the anime ink style",
    "asked": [],
    "areas": ["modeling_3d"],
    "searches": [],
    "styles": [],
    "feedback": [],
}
THIN = {
    "statement": "Keep the outlines of anime models thin",
    "quote": "contorni troppo spessi",
    "lasting": True,
}
SHIPPED = styles_mod.built_in


@pytest.fixture
def bench(
    home: Path, tmp_path: Path, fake_claude: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> Bench:
    monkeypatch.setattr(styles_mod, "built_in", lambda: ())  # only the styles made here
    context, _, _ = initialize(home)
    styles = Styles(home)
    styles.save(style("anime-ink", "model", "anime a inchiostro"))
    styles.save(style("soft-toy", "model", "peluche"))
    made = Bench(context, fake_claude, tmp_path)
    made.intake = MAKE
    return made


@pytest.fixture
def web(bench: Bench) -> Any:
    with TestClient(create_app(bench.ctx, allowed_hosts={"testserver"})) as client:
        yield client


def test_a_style_goes_through_the_conversation(bench: Bench) -> None:
    ask = "Fammi una spada in stile anime a inchiostro"
    bench.send(ask, answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    assert "## anime ink (anime-ink)\n\nThe recipe of anime-ink." in call["stdin"]
    library = servers_of(call)["devflow_library"]
    assert library["args"][-4:-1] == ["mcp-server", "library", "--folder"]
    assert library["env"]["DEVFLOW_TASK_ID"].startswith("task_")
    assert "mcp__devflow_library__*" in " ".join(call["argv"])
    assert "devflow_library keeps reusable pieces" in option(call, "--append-system-prompt")

    # The next message names none: the session goes on, and knows the recipe.
    bench.intake = {**MAKE, "kind": "change", "english": "Make the blade longer, please now"}
    bench.send("Adesso fai la lama un po' più lunga", answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    assert option(call, "--resume") == "session-1"
    assert "The style of this conversation so far: anime ink (anime-ink)" in call["stdin"]
    assert "The recipe of anime-ink" not in call["stdin"]

    # Another one of the same kind takes its place, with its recipe.
    bench.send("Rifalla come un peluche, morbida e tonda", answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    assert "The recipe of soft-toy." in call["stdin"] and "so far" not in call["stdin"]


def test_a_question_brings_neither_library_nor_recipe(bench: Bench) -> None:
    bench.intake = {**MAKE, "kind": "question"}
    bench.send("Come si fa lo stile anime a inchiostro?", "Così.")
    (call,) = bench.claude.calls()
    assert "devflow_library" not in servers_of(call) and "The recipe" not in call["stdin"]


def test_what_the_user_says_reaches_the_running_session(bench: Bench, web: Any) -> None:
    bench.send("Fammi una spada in stile anime a inchiostro", answer("Fatto.", summary="done"))
    bench.intake = {**MAKE, "kind": "change", "feedback": [THIN]}
    said = "I contorni troppo spessi non mi piacciono, mai più così"
    turn = bench.send(said, answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    # The session goes on, and gets the rule that is new since it started.
    assert option(call, "--resume") == "session-1"
    assert call["stdin"].count("- Keep the outlines of anime models thin") == 1
    (rule,) = bench.ctx.experience.list_records(status=KnowledgeStatus.VALIDATED)
    assert rule.provenance["areas"] == ["modeling_3d"]
    assert rule.provenance["styles"] == ["anime-ink"]

    # It is told once.
    bench.intake = {**MAKE, "kind": "change"}
    bench.send("Aggiungi una gemma rossa sull'elsa", answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    assert "--resume" in call["argv"] and "outlines" not in call["stdin"]

    shown = web.get(f"/api/conversations/{bench.conversation}").json()["messages"]
    (message,) = [m for m in shown if m["role"] == "user" and m["task_id"] == turn.task.id]
    assert [r["quote"] for r in message["learned"]] == ["contorni troppo spessi"]

    # Taken back with one click: the line goes, and the session hears of it.
    r = web.post(f"/api/experience/{rule.id}/invalidate", json={"reason": "undone"}, headers=H)
    assert r.json()["status"] == "superseded"
    shown = web.get(f"/api/conversations/{bench.conversation}").json()["messages"]
    assert not any(m.get("learned") for m in shown)
    bench.send("E adesso falla blu con una lama più larga", answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    assert "These rules no longer hold:\n- Keep the outlines" in call["stdin"]


def test_a_new_conversation_starts_with_the_rules_for_its_work(bench: Bench) -> None:
    bench.intake = {**MAKE, "feedback": [THIN]}
    bench.send("Una spada: contorni troppo spessi mai", answer("Fatto.", summary="done"))
    bench.conversation = bench.ctx.chat.create_conversation(project=bench.project).id
    bench.intake = MAKE
    bench.send("Fammi uno scudo tondo di legno", answer("Fatto.", summary="done"))
    (call,) = bench.claude.calls()
    assert "--resume" not in call["argv"]
    rule = '- Keep the outlines of anime models thin (the user: "contorni troppo spessi")'
    assert rule in call["stdin"]


def test_the_thumbs_teach(bench: Bench, web: Any) -> None:
    lessons = [{"statement": "Freeze every transform before export", "evidence": "sizes held"}]
    turn = bench.send("Fammi una spada", answer("Fatto.", summary="done", lessons=lessons))
    task_id = turn.task.id
    (candidate,) = bench.ctx.experience.list_records()
    assert candidate.status == KnowledgeStatus.CANDIDATE
    library = Library(bench.ctx.db)
    root = bench.tmp / "game"
    (root / "a.luau").write_text("return 1")
    piece = {"id": "a-piece", "kind": "code", "title": "A", "about": "a", "use": "u"}
    library.save(Item.model_validate({**piece, "files": ["a.luau"]}), root, task_id=task_id)

    def last() -> dict[str, Any]:
        found = web.get(f"/api/conversations/{bench.conversation}").json()["messages"]
        return dict(found[-1])

    assert last()["rating"] == 0
    r = web.post(f"/api/tasks/{task_id}/rating", json={"rating": 1}, headers=H)
    assert r.json() == {"learned": []} and last()["rating"] == 1
    assert bench.ctx.experience.get(candidate.id).status == KnowledgeStatus.VALIDATED
    (item,) = [i for i in web.get("/api/library").json() if i["own"]]
    assert (item["id"], item["rating"], item["uses"], item["versions"]) == ("a-piece", 1, 1, [1])
    assert item["bytes"] == 8 and "folder" not in item

    bench.intake = {"feedback": [{**THIN, "quote": "Contorni troppo spessi"}]}
    bench.send("Grazie", "Prego.")  # gives the fake the new answer for the next reading
    r = web.post(
        f"/api/tasks/{task_id}/rating",
        json={"rating": -1, "text": "contorni troppo spessi"},
        headers=H,
    )
    (learned,) = r.json()["learned"]
    assert bench.ctx.experience.get(learned).provenance["quote"] == "Contorni troppo spessi"
    assert bench.ctx.experience.get(candidate.id).status == KnowledgeStatus.CANDIDATE
    assert library.get("a-piece").rating == -1
    assert (
        web.post(f"/api/tasks/{task_id}/rating", json={"rating": 5}, headers=H).status_code == 422
    )

    r = web.delete("/api/library/a-piece", headers=H)
    assert r.status_code == 200 and web.delete("/api/library/a-piece", headers=H).status_code == 404


def test_without_a_model_the_users_words_are_the_rule(bench: Bench) -> None:
    turn = bench.send("Fammi una spada", answer("Fatto.", summary="done"))
    bench.ctx.chat.assistant.intake = bench.ctx.chat.assistant.intake.model_copy(  # type: ignore[union-attr]
        update={"enabled": False}
    )
    (learned,) = bench.ctx.chat.rate(turn.task.id, -1, "la lama è storta")
    record = bench.ctx.experience.get(learned)
    assert '"la lama è storta"' in record.statement and record.evidence == ["la lama è storta"]


def test_styles_over_http(
    bench: Bench, web: Any, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(styles_mod, "built_in", SHIPPED)
    picture = bench.tmp / "a.png"
    picture.write_bytes(b"\x89PNG")
    Styles(home).save(style("anime-ink", "model", "anime a inchiostro"), picture)
    folder = home / "repertoire" / "styles" / "broken"
    folder.mkdir()
    (folder / "style.json").write_text("{", encoding="utf-8")
    found = web.get("/api/styles").json()
    mine = {s["id"]: s for s in found["styles"] if s["own"]}
    assert set(mine) == {"anime-ink", "soft-toy"} and found["notes"][0].startswith(
        "broken: Invalid JSON"
    )
    assert mine["soft-toy"]["picture"] == "" and "recipe" not in mine["anime-ink"]
    r = web.get(mine["anime-ink"]["picture"])
    assert r.content == b"\x89PNG" and r.headers["x-content-type-options"] == "nosniff"
    assert web.get("/api/styles/anime-ink/style.json").status_code == 404
    shipped = [s for s in found["styles"] if not s["own"]]
    assert shipped and all(s["picture"].startswith("/static/styles/") for s in shipped)
    assert web.get(shipped[0]["picture"]).status_code == 200

    assert web.delete("/api/styles/anime-ink").status_code == 403  # not from this page
    assert web.delete("/api/styles/anime-ink", headers=H).json() == {"removed": "anime-ink"}
    assert web.delete(f"/api/styles/{shipped[0]['id']}", headers=H).status_code == 404


def test_the_pages_have_words_for_what_the_server_says() -> None:
    texts = (STATIC_DIR / "i18n.js").read_text(encoding="utf-8")
    for kind in KINDS:
        assert f'"enum.style.{kind}"' in texts
    for kind in ITEM_KINDS:
        assert f'"enum.library.{kind}"' in texts
    page = (STATIC_DIR / "views.js").read_text(encoding="utf-8")
    service = Path(experience_service.__file__).read_text(encoding="utf-8")
    for why in (RATING, "another task found the same", "DevFlow's checks passed"):
        assert why in service and f'"{why}": "experience.why_' in page


def test_the_form_knows_the_users_own_styles(
    bench: Bench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "helper.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_HELPER_RECORD", str(log))
    record = bench.claude.env
    bench.claude.env = lambda fixture, **kw: {  # type: ignore[method-assign]
        **record(fixture, **kw),
        "FAKE_CLAUDE_HELPER_RECORD": str(log),
    }
    bench.intake = {**MAKE, "styles": ["soft-toy"]}
    turn = bench.send("Fammi un orso da abbracciare", answer("Ecco l'orso.", summary="done"))
    bench.send("Adesso anche un coniglio con le orecchie", answer("Fatto.", summary="done"))
    first, second = (json.loads(line) for line in log.read_text().splitlines())
    assert '"soft-toy"' in " ".join(first["argv"]) and "- soft-toy: soft toy" in first["stdin"]
    assert "The last answer they got" not in first["stdin"]
    assert "# The last answer they got\n\nEcco l'orso." in second["stdin"]
    recorded = bench.ctx.chat.assistant.recorded(turn.task.id)  # type: ignore[union-attr]
    assert recorded is not None and recorded.styles == ["soft-toy"]
