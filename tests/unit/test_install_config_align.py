"""Extra tests for install/config path alignment."""

from __future__ import annotations

from pathlib import Path

import yaml

from ami.cli import cmd_config_show, cmd_setup_provider, main
from ami.day0.paths import config_path_for, resolve_config_path
from ami.day0.providers import write_env_key


def test_config_path_prefers_config_yaml(tmp_path: Path):
    home = tmp_path / "h"
    home.mkdir()
    assert resolve_config_path(home) == home / "config.yaml"
    assert config_path_for(home) == home / "config.yaml"


def test_legacy_ami_config_still_resolved(tmp_path: Path):
    home = tmp_path / "leg"
    home.mkdir()
    (home / "ami_config.yaml").write_text("llm: {backend: ollama}\n", encoding="utf-8")
    assert resolve_config_path(home) == home / "ami_config.yaml"


def test_write_env_key_no_echo(tmp_path: Path):
    env = tmp_path / ".env"
    write_env_key(env, "XAI_API_KEY", "secret-value-xyz")
    text = env.read_text(encoding="utf-8")
    assert "XAI_API_KEY=secret-value-xyz" in text
    write_env_key(env, "XAI_API_KEY", "rotated")
    text2 = env.read_text(encoding="utf-8")
    assert text2.count("XAI_API_KEY=") == 1
    assert "rotated" in text2


def test_provider_api_key_and_show(tmp_path: Path, capsys):
    home = tmp_path / "c"
    assert (
        cmd_setup_provider(
            backend="xai",
            api_key="k-test",
            open_console=False,
            ami_home=home,
        )
        == 0
    )
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["llm"]["backend"] == "xai"
    env = (home / ".env").read_text(encoding="utf-8")
    assert "XAI_API_KEY=k-test" in env
    assert cmd_config_show(ami_home=home) == 0
    out = capsys.readouterr().out
    assert "config.yaml" in out
    assert "k-test" not in out


def test_cli_config_alias(tmp_path: Path):
    home = tmp_path / "a"
    rc = main(["config", "--profile", "glass", "--backend", "ollama", "--model", "x", "--ami-home", str(home), "--no-doctor"])
    assert rc == 0
    assert (home / "config.yaml").is_file()
