"""device profile + sync setup (standard Process A/B)."""

from __future__ import annotations

from pathlib import Path

import yaml

from ami.cli import (
    cmd_doctor,
    cmd_setup,
    cmd_setup_device,
    cmd_setup_sync,
    main,
)
from ami.day0.device_setup import (
    DEFAULT_PROFILE,
    apply_device_profile,
    apply_sync_provider,
    get_profile,
    list_profile_ids,
    validate_sync_config,
)


def test_profiles_include_glass_and_family():
    ids = set(list_profile_ids())
    assert {"glass", "desk", "keep", "pocket", "kids"} <= ids
    assert DEFAULT_PROFILE == "glass"
    g = get_profile("glass")
    assert "corespace" in g.enabled_headspaces
    assert "neighbors" in g.enabled_headspaces


def test_apply_glass_only_shipped_builtins():
    data: dict = {}
    apply_device_profile(data, "glass")
    assert data["device"]["profile"] == "glass"
    assert data["enabled_headspaces"] == [
        "corespace",
        "markdown",
        "neighbors",
        "keeper",
        "hearth",
        "teacher",
    ]
    assert data["entry_headspaces"] == ["corespace"]
    assert "keeper" in data["device"]["planned_headspaces"]
    assert data["llm"]["backend"] == "xai"
    assert data["llm"]["model"] == "grok-2-latest"
    assert data["sync"]["provider"] == "none"


def test_apply_keep_portable_lists_full_intent():
    data: dict = {}
    apply_device_profile(data, "keep", only_shipped=False)
    assert "ward" in data["enabled_headspaces"]
    assert "forge" in data["enabled_headspaces"]
    assert data["sync"]["provider"] == "lan"


def test_sync_cloud_requires_url():
    try:
        apply_sync_provider({}, provider="cloud", endpoint="")
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "cloud" in str(exc).lower()


def test_sync_lan_default_endpoint():
    data: dict = {}
    apply_sync_provider(data, provider="lan")
    assert data["sync"]["provider"] == "lan"
    assert data["sync"]["endpoint"].startswith("http")
    assert validate_sync_config(data) == []


def test_cmd_setup_device_glass(tmp_path: Path):
    home = tmp_path / "d"
    assert cmd_setup_device(profile="glass", ami_home=home) == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["device"]["profile"] == "glass"
    assert data["enabled_headspaces"] == [
        "corespace",
        "markdown",
        "neighbors",
        "keeper",
        "hearth",
        "teacher",
    ]
    assert (home / "data" / "corespace").is_dir()
    assert (home / "data" / "neighbors").is_dir()


def test_cmd_setup_sync_none(tmp_path: Path):
    home = tmp_path / "s"
    assert cmd_setup_device(profile="glass", ami_home=home) == 0
    assert cmd_setup_sync(provider="none", ami_home=home) == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["sync"]["provider"] == "none"


def test_cmd_setup_standard_profile(tmp_path: Path):
    home = tmp_path / "std"
    rc = cmd_setup(ami_home=home, profile="glass", doctor_after=False, pull=False)
    assert rc == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["device"]["profile"] == "glass"
    assert data["enabled_headspaces"][0] == "corespace"


def test_cli_setup_device_and_sync(tmp_path: Path):
    home = tmp_path / "cli"
    rc = main(["setup", "device", "--profile", "glass", "--ami-home", str(home)])
    assert rc == 0
    rc2 = main(
        [
            "setup",
            "sync",
            "--provider",
            "cloud",
            "--url",
            "https://sync.example/v1",
            "--ami-home",
            str(home),
        ]
    )
    assert rc2 == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["sync"]["provider"] == "cloud"
    assert data["sync"]["endpoint"] == "https://sync.example/v1"


def test_doctor_shows_profile_and_sync(tmp_path: Path, capsys):
    home = tmp_path / "doc"
    assert (
        cmd_setup(
            ami_home=home,
            profile="glass",
            backend="ollama",
            model="llama3.2:1b",
            doctor_after=False,
        )
        == 0
    )
    rc = cmd_doctor(ami_home=home, probe=False)
    out = capsys.readouterr().out
    assert rc == 0
    assert "profile:" in out
    assert "glass" in out
    assert "sync:" in out
