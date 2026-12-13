"""setup + doctor: config SoR path, provider write, model helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import yaml

from ami.cli import (
    cmd_doctor,
    cmd_setup,
    cmd_setup_bootstrap,
    cmd_setup_models_list,
    cmd_setup_provider,
    main,
)
from ami.day0.provider_setup import (
    apply_llm_provider,
    apply_stt,
    config_path_for,
    diagnose_provider,
    ollama_native_base,
    pull_ollama_model,
)


def test_config_sor_path_is_ami_config_yaml(tmp_path: Path):
    home = tmp_path / ".ami"
    assert config_path_for(home) == home / "config.yaml"


def test_setup_bootstrap_writes_config_template(tmp_path: Path):
    home = tmp_path / "amihome"
    assert cmd_setup_bootstrap(ami_home=home) == 0
    cfg = home / "config.yaml"
    assert cfg.is_file()
    text = cfg.read_text(encoding="utf-8")
    assert "enabled_headspaces" in text
    assert "llm:" in text
    assert (home / "resources" / "models").is_dir()
    assert (home / ".env").is_file()
    # idempotent
    assert cmd_setup_bootstrap(ami_home=home) == 0
    assert "enabled_headspaces" in cfg.read_text(encoding="utf-8")


def test_setup_provider_writes_ollama(tmp_path: Path):
    home = tmp_path / "h"
    rc = cmd_setup_provider(
        backend="ollama",
        model="tinyllama:latest",
        base_url="http://127.0.0.1:11434/v1",
        pull=False,
        ami_home=home,
    )
    assert rc == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["llm"]["backend"] == "ollama"
    assert data["llm"]["model"] == "tinyllama:latest"
    assert data["llm"]["ollama_base_url"] == "http://127.0.0.1:11434/v1"
    assert data["stt"]["backend"] == "local"


def test_setup_provider_xai_no_pull(tmp_path: Path):
    home = tmp_path / "h2"
    rc = cmd_setup_provider(backend="xai", model="grok-2", pull=False, ami_home=home)
    assert rc == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["llm"]["backend"] == "xai"
    assert data["llm"]["model"] == "grok-2"


def test_apply_llm_rejects_bad_backend():
    try:
        apply_llm_provider({}, backend="nope")
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "unsupported" in str(exc)


def test_ollama_native_base_strips_v1():
    assert ollama_native_base("http://192.168.0.10:11434/v1") == "http://192.168.0.10:11434"
    assert ollama_native_base("http://127.0.0.1:11434") == "http://127.0.0.1:11434"


def test_doctor_missing_config_fails(tmp_path: Path, capsys):
    home = tmp_path / "empty"
    home.mkdir()
    rc = cmd_doctor(ami_home=home, probe=False)
    out = capsys.readouterr().out
    assert rc == 1
    assert "MISSING" in out
    assert "NOT READY" in out


def test_doctor_after_setup_no_probe(tmp_path: Path, capsys):
    home = tmp_path / "ready"
    # override to ollama so doctor does not require cloud key without probe
    assert (
        cmd_setup(
            ami_home=home,
            doctor_after=False,
            profile="glass",
            backend="ollama",
            model="llama3.2:1b",
        )
        == 0
    )
    rc = cmd_doctor(ami_home=home, probe=False)
    out = capsys.readouterr().out
    assert "config:" in out
    assert str(home / "config.yaml") in out
    assert rc == 0
    assert "READY" in out


def test_diagnose_cloud_missing_key(tmp_path: Path):
    home = tmp_path / "cloud"
    cmd_setup_bootstrap(ami_home=home)
    path = home / "config.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    apply_llm_provider(data, backend="xai", model="grok")
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    report = diagnose_provider(data, ami_home=home, probe_network=False)
    secrets = [i for i in report.items if i.name == "llm_secrets"]
    assert secrets and secrets[0].ok is False


def test_cli_main_setup_and_doctor(tmp_path: Path, monkeypatch, capsys):
    home = tmp_path / "cli"
    rc = main(["setup", "--ami-home", str(home), "--no-doctor", "--backend", "ollama", "--model", "x"])
    assert rc == 0
    assert (home / "config.yaml").is_file()
    rc2 = main(["doctor", "--ami-home", str(home), "--no-probe"])
    assert rc2 == 0
    out = capsys.readouterr().out
    assert "AMI doctor" in out


def test_cli_setup_provider_subcommand(tmp_path: Path):
    home = tmp_path / "p"
    rc = main(
        [
            "config",
            "provider",
            "--backend",
            "ollama",
            "--model",
            "phi3:mini",
            "--ami-home",
            str(home),
        ]
    )
    assert rc == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["llm"]["model"] == "phi3:mini"


def test_pull_ollama_model_unreachable_returns_false():
    ok, msg = pull_ollama_model(
        "nosuch:model",
        openai_base_url="http://127.0.0.1:1/v1",
        timeout=1.0,
        use_cli=False,
    )
    assert ok is False
    assert "pull failed" in msg.lower() or "failed" in msg.lower()


def test_models_list_unreachable(tmp_path: Path, capsys):
    home = tmp_path / "ml"
    cmd_setup_provider(
        backend="ollama",
        model="x",
        base_url="http://127.0.0.1:1/v1",
        ami_home=home,
    )
    rc = cmd_setup_models_list(ami_home=home)
    assert rc == 1
    assert "FAIL" in capsys.readouterr().out
