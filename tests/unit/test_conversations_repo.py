from __future__ import annotations

import pytest

from devflow.domain.enums import MessageRole
from devflow.errors import NotFoundError
from devflow.storage.db import Database
from devflow.storage.fts import match_query
from devflow.storage.repositories import conversations as repo


def test_messages_roundtrip_search_and_redaction(db: Database) -> None:
    with db.transaction() as conn:
        conv = repo.create(conn, title="t", project_id=None)
        repo.add_message(
            conn,
            conversation_id=conv.id,
            role=MessageRole.USER,
            content="Add a coin pickup sound with key sk-ant-api03-" + "Q" * 30,
        )
        repo.add_message(
            conn,
            conversation_id=conv.id,
            role=MessageRole.ASSISTANT,
            content="Added the coin pickup",
            metadata={"a": 1},
        )
        repo.add_message(
            conn, conversation_id=conv.id, role=MessageRole.USER, content="now the leaderboard"
        )
    with db.read() as conn:
        msgs = repo.list_messages(conn, conv.id)
        assert [m.content[:5] for m in msgs] == ["Add a", "Added", "now t"]
        assert "QQQQ" not in msgs[0].content
        assert repo.list_messages(conn, conv.id, limit=2)[0].content == "Added the coin pickup"
        hits = repo.search_messages(conn, "coin (pickup)* OR", conversation_id=conv.id)
        assert len(hits) == 2
        assert repo.search_messages(conn, "a an the") == []
        assert repo.get(conn, conv.id).updated_at == msgs[-1].created_at
        with pytest.raises(NotFoundError):
            repo.get(conn, "conv_missing")


def test_match_query_is_safe() -> None:
    query = match_query('fix "quotes" AND (parens) NEAR*')
    assert query == '"fix" OR "quotes" OR "parens" OR "near"'
    assert match_query("!!") is None
