from pathlib import Path

import pytest

from devflow.config.paths import default_home, resolve_home
from devflow.config.secrets import SecretRef, resolve_secret
from devflow.config.settings import DEFAULT_CONFIG_TOML, load_settings, write_default_config
from devflow.core.redaction import redact_text
from devflow.errors import ConfigError


def test_defaults_without_config_file(home: Path) -> None:
    settings = load_settings(home)
    assert settings.home == home.resolve()
    assert settings.claude_cli.billing_mode == "subscription"
    assert settings.claude_cli.permission_mode == "auto"
    assert settings.claude_cli.timeout_seconds == 0  # work has no time limit
    assert settings.execution.wait_seconds == 0
    assert settings.web.host == "127.0.0.1"
    assert settings.db_path == home.resolve() / "devflow.db"


def test_default_config_template_parses(home: Path) -> None:
    assert write_default_config(home / "config.toml")
    assert not write_default_config(home / "config.toml")
    settings = load_settings(home)
    assert settings.routines == []
    # The template documents secret references, never secret values.
    assert "sk-ant" not in DEFAULT_CONFIG_TOML


def test_env_overrides(home: Path) -> None:
    settings = load_settings(home, env={"DEVFLOW_LOG_LEVEL": "DEBUG", "DEVFLOW_WEB_PORT": "9001"})
    assert settings.log_level == "DEBUG"
    assert settings.web.port == 9001


def test_invalid_toml_is_config_error(home: Path) -> None:
    home.mkdir(parents=True)
    (home / "config.toml").write_text("log_level = [", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_settings(home)


def test_unknown_key_rejected(home: Path) -> None:
    home.mkdir(parents=True)
    (home / "config.toml").write_text("[claude_cli]\nunknown = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="unknown"):
        load_settings(home)


def test_routine_profile_validation(home: Path) -> None:
    home.mkdir(parents=True)
    (home / "config.toml").write_text(
        '[[routines]]\nname = "cloud"\nroutine_id = "trig_01ABC"\ntoken_ref = "env:TOK"\n',
        encoding="utf-8",
    )
    settings = load_settings(home)
    assert settings.routine("cloud") is not None
    (home / "config.toml").write_text(
        '[[routines]]\nname = "cloud"\nroutine_id = "bad"\ntoken_ref = "env:TOK"\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="routine_id"):
        load_settings(home)


def test_duplicate_routine_names_rejected(home: Path) -> None:
    home.mkdir(parents=True)
    block = '[[routines]]\nname = "a"\nroutine_id = "trig_1"\ntoken_ref = "env:T"\n'
    (home / "config.toml").write_text(block + block, encoding="utf-8")
    with pytest.raises(ConfigError, match="unique"):
        load_settings(home)


def test_home_resolution(tmp_path: Path) -> None:
    assert resolve_home(tmp_path / "x", env={}) == (tmp_path / "x").resolve()
    assert resolve_home(None, env={"DEVFLOW_HOME": str(tmp_path / "y")}) == (tmp_path / "y")
    assert default_home({"LOCALAPPDATA": "C:/Users/u/AppData/Local"}, "win32").name == "DevFlow"
    assert default_home({"XDG_DATA_HOME": str(tmp_path)}, "linux") == tmp_path / "devflow"


def test_secret_refs() -> None:
    assert SecretRef.parse("env:FOO").describe() == "environment variable FOO"
    with pytest.raises(ConfigError):
        SecretRef.parse("plain-value")
    with pytest.raises(ConfigError):
        SecretRef.parse("keyring:noslash")
    value = resolve_secret("env:MY_TOKEN", env={"MY_TOKEN": "routine-secret-value"})
    assert value == "routine-secret-value"
    # Resolved secrets are registered for redaction.
    assert "routine-secret-value" not in redact_text("leak routine-secret-value")
    assert resolve_secret("env:MISSING", env={}) is None


def test_routing_and_interpretation_sections_parse(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.toml").write_text(
        """
[interpretation]
model = "haiku"
effort = "low"

[[routing.rules]]
name = "hard art"
domains = ["3D_Art", " "]
complexity = ["high"]
model = "opus"
effort = "high"
""",
        encoding="utf-8",
    )
    settings = load_settings(home)
    assert (settings.interpretation.model, settings.interpretation.effort) == ("haiku", "low")
    (rule,) = settings.routing.rules
    assert rule.domains == ["3d_art"] and rule.complexity == ["high"]
    (home / "config.toml").write_text(
        '[[routing.rules]]\nname = "x"\ncomplexity = ["huge"]\n', encoding="utf-8"
    )
    with pytest.raises(ConfigError):
        load_settings(home)


def test_the_relay_of_the_phone_link_is_a_plain_address(home: Path) -> None:
    home.mkdir(parents=True)
    config = home / "config.toml"
    config.write_text('[mobile]\nrelay = "https://push.example.org/ntfy/"\n', encoding="utf-8")
    assert load_settings(home=home).mobile.relay == "https://push.example.org/ntfy"
    for wrong in (
        "ntfy.sh",
        "ftp://x.org",
        "https://a:b@x.org",
        "https://x.org/?a",
        "https://x .org",
    ):
        config.write_text(f'[mobile]\nrelay = "{wrong}"\n', encoding="utf-8")
        with pytest.raises(ConfigError, match="relay"):
            load_settings(home=home)
