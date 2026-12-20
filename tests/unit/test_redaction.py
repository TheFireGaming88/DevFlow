import logging
from pathlib import Path

from devflow.core.logging_setup import configure_logging, get_logger
from devflow.core.redaction import (
    REDACTED,
    contains_secret,
    redact,
    redact_text,
    register_secret,
)


def test_anthropic_tokens_redacted() -> None:
    text = "token sk-ant-oat01-abcdefghijklmnop and key sk-ant-api03-ZZZZZZZZZZZZ"
    out = redact_text(text)
    assert "sk-ant-oat01" not in out and "sk-ant-api03" not in out
    assert out.count(REDACTED) == 2


def test_bearer_and_key_value_redacted() -> None:
    out = redact_text("Authorization: Bearer abcdefghijklmnopqrstuvwxyz123")
    assert "abcdefghijklmnopqrstuvwxyz123" not in out
    out = redact_text("ANTHROPIC_API_KEY=supersecretvalue123 other=ok")
    assert "supersecretvalue123" not in out
    assert "other=ok" in out


def test_github_token_and_private_key() -> None:
    assert REDACTED in redact_text("ghp_" + "a" * 36)
    block = "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----"
    assert redact_text(block) == REDACTED


def test_registered_secret_redacted_exactly() -> None:
    register_secret("my-custom-value-42")
    assert redact_text("value is my-custom-value-42!") == f"value is {REDACTED}!"


def test_structured_redaction_by_key() -> None:
    data = {"token": "abc123456", "nested": [{"password": "hunter2hunter2"}], "ok": "plain"}
    out = redact(data)
    assert out["token"] == REDACTED
    assert out["nested"][0]["password"] == REDACTED
    assert out["ok"] == "plain"


def test_plain_text_untouched() -> None:
    text = "Create a smooth low-poly dog in meshed studs style"
    assert redact_text(text) == text
    assert not contains_secret(text)


def test_log_file_never_contains_secret(tmp_path: Path) -> None:
    configure_logging("DEBUG", tmp_path)
    get_logger("test").info("calling with %s", "sk-ant-oat01-SHOULDNOTAPPEAR123")
    for handler in logging.getLogger("devflow").handlers:
        handler.flush()
    content = (tmp_path / "devflow.log").read_text()
    assert "SHOULDNOTAPPEAR" not in content
    assert REDACTED in content


def test_descriptive_keys_are_not_blanked_but_values_still_scanned() -> None:
    from devflow.core.redaction import redact

    data = {"apiKeySource": "none", "token_ref": "env:DEVFLOW_ROUTINE_TOKEN", "api_key": "abc"}
    out = redact(data)
    assert out["apiKeySource"] == "none"
    assert out["token_ref"] == "env:DEVFLOW_ROUTINE_TOKEN"
    assert out["api_key"] != "abc"
    leaked = redact({"apiKeySource": "sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA"})
    assert "AAAAAAAA" not in leaked["apiKeySource"]


def test_url_credentials_redacted() -> None:
    text = "fatal: unable to access 'https://bob:hunter22secret@github.com/o/r.git/'"
    out = redact_text(text)
    assert "hunter22secret" not in out and "bob" not in out
    assert "https://[REDACTED]@github.com/o/r.git/" in out
    assert redact_text("see https://github.com/o/r") == "see https://github.com/o/r"
