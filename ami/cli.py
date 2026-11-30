"""AMI operator CLI (Python-first) — primary kiosk launcher surface.

Config SoR: ~/.ami/ami_config.yaml  (or $AMI_HOME/ami_config.yaml)
Releases:  ~/.ami/releases/{CURRENT,PREVIOUS,<tag>/}
Plugins:   ~/.ami/plugins/<id>/
Secrets:   ~/.ami/.env
Models:    ~/.ami/resources/models/  (+ Ollama library for LLM weights)

Day-zero hammers:
  python -m ami.cli setup
  python -m ami.cli setup provider --backend ollama --model llama3.2:1b --pull
  python -m ami.cli setup models pull llama3.2:1b
  python -m ami.cli doctor

Also:
  python -m ami.cli init              # alias: setup bootstrap only
  python -m ami.cli secrets check
  python -m ami.cli systemd install|status
  python -m ami.cli plugin list|enable|disable|install|validate
  python -m ami.cli release status|install|activate|rollback|list
  python -m ami.cli directory serve
  python -m ami.cli run
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import yaml

from ami.core.config import Config, get_config_filepath


def _resolve_ami_home(override: Optional[str | Path] = None) -> Path:
    from ami.day0.provider_setup import ami_home_from_env

    if override:
        return Path(override).expanduser()
    return ami_home_from_env()


def _config_path(ami_home: Optional[Path] = None) -> Path:
    if ami_home is not None:
        from ami.day0.provider_setup import config_path_for

        return config_path_for(ami_home)
    # default device path (same as Config)
    return get_config_filepath()


def _load_raw_config(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config root must be a mapping: {path}")
    return data


def _save_raw_config(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False)


def _enabled_list(data: Dict[str, Any]) -> List[str]:
    raw = data.get("enabled_headspaces") or []
    if not isinstance(raw, list):
        return []
    return [str(x).strip() for x in raw if str(x).strip()]


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _template_path() -> Path:
    return _repo_root() / "config_template.yaml"


def cmd_plugin_list(*, config_path: Optional[Path] = None) -> int:
    path = config_path or get_config_filepath()
    data = _load_raw_config(path)
    enabled = set(_enabled_list(data))

    cfg = Config()
    from ami.core.registry import PluginCache

    cache = PluginCache.load_from_plugin_dir(cfg.builtin_plugins, cfg.plugins_dir)
    names = sorted(cache.names)
    if not names:
        print("(no plugins discovered)")
        print(f"config: {path}")
        return 0

    print(f"{'NAME':<16} {'VERSION':<10} {'SOURCE':<12} ENABLED")
    for name in names:
        plugin = cache[name]
        if plugin is None:
            continue
        on = "yes" if name in enabled else "no"
        src = "builtin" if plugin.repo_url == "builtin" else "plugin"
        print(f"{name:<16} {plugin.version:<10} {src:<12} {on}")
    print(f"\nconfig: {path}")
    print(f"plugins dir: {cfg.plugins_dir}")
    return 0


def cmd_plugin_enable(name: str, *, config_path: Optional[Path] = None) -> int:
    path = config_path or get_config_filepath()
    data = _load_raw_config(path)
    enabled = _enabled_list(data)
    key = name.strip()
    if not key:
        print("plugin name required", file=sys.stderr)
        return 2
    if key == "old":
        print("refusing to enable attic package 'old'", file=sys.stderr)
        return 2
    if key not in enabled:
        enabled.append(key)
        data["enabled_headspaces"] = enabled
        _save_raw_config(path, data)
        print(f"enabled: {key}")
    else:
        print(f"already enabled: {key}")
    return 0


def cmd_plugin_disable(name: str, *, config_path: Optional[Path] = None) -> int:
    path = config_path or get_config_filepath()
    data = _load_raw_config(path)
    enabled = _enabled_list(data)
    key = name.strip()
    if key not in enabled:
        print(f"not enabled: {key}")
        return 0
    data["enabled_headspaces"] = [x for x in enabled if x != key]
    _save_raw_config(path, data)
    print(f"disabled: {key}")
    return 0


def cmd_plugin_validate(path_str: str) -> int:
    from ami.lifecycle import validate_plugin_dir

    contract = validate_plugin_dir(Path(path_str))
    print(f"id: {contract.id}")
    print(f"version: {contract.version}")
    print(f"source: {contract.source}")
    print(f"exports: {contract.exports}")
    for w in contract.warnings:
        print(f"warning: {w}")
    if contract.ok:
        print("OK")
        return 0
    for e in contract.errors:
        print(f"error: {e}", file=sys.stderr)
    return 1


def cmd_plugin_install(spec: str, *, enable: bool = False) -> int:
    from ami.lifecycle import install_plugin

    cfg = Config()
    result = install_plugin(
        spec,
        plugins_dir=cfg.plugins_dir,
        enable=enable,
        config_path=get_config_filepath() if enable else None,
    )
    print(result.message)
    return 0 if result.ok else 1


def _release_store():
    from ami.lifecycle import ReleaseStore

    cfg = Config()
    return ReleaseStore(cfg.releases_dir, source_repo=cfg.repo_root)


def cmd_release_status() -> int:
    print(_release_store().status())
    return 0


def cmd_release_list() -> int:
    store = _release_store()
    tags = store.list_tags()
    cur = store.current_tag()
    for t in tags:
        mark = " *" if t == cur else ""
        print(f"{t}{mark}")
    if not tags:
        print("(no releases installed)")
    return 0


def cmd_release_install(tag: str, *, no_smoke: bool = False) -> int:
    result = _release_store().install_tag(tag, run_smoke=not no_smoke)
    print(result.message)
    return 0 if result.ok else 1


def cmd_release_activate(tag: str) -> int:
    result = _release_store().activate(tag)
    print(result.message)
    return 0 if result.ok else 1


def cmd_release_rollback() -> int:
    result = _release_store().rollback()
    print(result.message)
    return 0 if result.ok else 1


def cmd_doctor(
    *,
    ami_home: Optional[Path] = None,
    probe: bool = True,
    strict: bool = False,
) -> int:
    """
    Day-zero health gate.

    Always checks config path SoR, routing, secrets presence, imports.
    With probe (default): Ollama reachability + model presence, or cloud key presence.
    Exit 1 if critical checks fail (or any fail when --strict).
    """
    from ami.day0.provider_setup import diagnose_provider, models_dir_for
    from ami.day0.bootstrap import secrets_status

    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    # Prefer not requiring Config singleton when AMI_HOME override is used
    data = _load_raw_config(path)
    enabled = _enabled_list(data)

    print("AMI doctor")
    print(f"  ami_home:   {home}")
    print(f"  config:     {path} ({'ok' if path.is_file() else 'MISSING — ami setup'})")
    print(f"  template:   {_template_path()} ({'ok' if _template_path().is_file() else 'MISSING'})")
    print(f"  models:     {models_dir_for(home)}")

    # Paths via Config only when using default home (singleton)
    if ami_home is None and not os.environ.get("AMI_HOME"):
        try:
            cfg = Config()
            print(f"  data dir:   {cfg.data_dir}")
            print(f"  plugins:    {cfg.plugins_dir} ({'ok' if cfg.plugins_dir.is_dir() else 'missing'})")
            print(f"  releases:   {cfg.releases_dir}")
            print(f"  convos:     {cfg.convos_dir}")
        except Exception as exc:
            print(f"  data dir:   error {exc}")
    else:
        print(f"  data dir:   {home / 'data'}")
        print(f"  plugins:    {home / 'plugins'}")
        print(f"  releases:   {home / 'releases'}")
        print(f"  convos:     {home / 'conversations'}")

    print(f"  enabled:    {', '.join(enabled) or '(none)'}")
    if not enabled:
        print("  WARN:       enabled_headspaces empty")

    routing = data.get("routing") or {}
    speak = routing.get("speak", "auto")
    entry_mode = routing.get("entry", "corespace_prefer")
    print(f"  entry:      {entry_mode}")
    print(f"  speak:      {speak}")
    entry_hs = data.get("entry_headspaces")
    entry_errs: List[str] = []
    if entry_hs is None:
        print("  entry_hs:   (default corespace if enabled)")
    else:
        print(f"  entry_hs:   {', '.join(str(x) for x in entry_hs) if isinstance(entry_hs, list) else entry_hs}")
        try:
            from ami.ai.routing.system1 import validate_entry_subset

            entry_errs = validate_entry_subset(
                enabled, entry_hs if isinstance(entry_hs, list) else [entry_hs]
            )
            for e in entry_errs:
                print(f"  WARN:       {e}")
        except Exception:
            pass
    s1 = routing.get("system1") or {}
    if s1:
        print(
            f"  system1:    mode={s1.get('mode', 'rules')} "
            f"direct>={s1.get('confidence_direct', 0.75)} "
            f"enter>={s1.get('confidence_enter', 0.45)}"
        )

    env_path = home / ".env"
    st = secrets_status(env_path)
    print(f"  secrets:    {env_path} ({'ok' if st.get('exists') else 'MISSING — ami setup'})")
    keys_set = st.get("keys_set") or []
    if isinstance(keys_set, list) and keys_set:
        print(f"  secrets set:{', '.join(str(k) for k in keys_set)}")

    # Provider / models
    print("  --- provider ---")
    report = diagnose_provider(data, ami_home=home, probe_network=probe)
    critical_fail = False
    any_fail = False
    for item in report.items:
        if item.name == "config":
            continue  # already printed
        mark = "ok" if item.ok else ("FAIL" if item.critical else "WARN")
        print(f"  {item.name + ':':<14}{mark} — {item.detail}")
        if not item.ok:
            any_fail = True
            if item.critical:
                critical_fail = True

    # last receipt
    convos = home / "conversations"
    last = None
    try:
        for sess in sorted(convos.glob("*")):
            if not sess.is_dir():
                continue
            turns = sess / "turns"
            if not turns.is_dir():
                continue
            for tf in sorted(turns.glob("*.json"), reverse=True):
                last = tf
                break
            if last:
                break
    except OSError:
        last = None
    print(f"  last turn:  {last or '(none)'}")

    # release status one-liner (default home only)
    if ami_home is None and not os.environ.get("AMI_HOME"):
        try:
            store = _release_store()
            print(
                f"  release:    current={store.current_tag() or '(none)'} "
                f"previous={store.previous_tag() or '(none)'}"
            )
        except Exception as exc:
            print(f"  release:    error {exc}")

    # smoke import of live source
    try:
        import ami  # noqa: F401
        import ami.headspace.hub  # noqa: F401

        print("  import:     ok")
        import_ok = True
    except Exception as exc:
        print(f"  import:     FAIL {exc}")
        import_ok = False
        critical_fail = True

    if not path.is_file():
        critical_fail = True
    if entry_errs:
        any_fail = True

    print("  ---")
    if critical_fail or (strict and any_fail):
        print("  result:     NOT READY — fix FAILs, then re-run doctor")
        print("  hint:       ami setup && ami setup provider --backend ollama --model llama3.2:1b --pull")
        return 1
    if any_fail:
        print("  result:     READY WITH WARNINGS")
        return 0
    print("  result:     READY")
    return 0 if import_ok else 1


def cmd_setup_bootstrap(
    *,
    ami_home: Optional[Path] = None,
    force_config: bool = False,
    force_env: bool = False,
) -> int:
    """Ensure ~/.ami layout + ami_config.yaml + .env scaffold."""
    from ami.day0 import bootstrap

    home = ami_home  # None → default ~/.ami inside bootstrap
    result = bootstrap(
        ami_home=home,
        template_path=_template_path(),
        force_config=force_config,
        force_env=force_env,
    )
    print("AMI setup")
    print(f"  ami_home:   {result.ami_home}")
    for msg in result.messages:
        print(f"  {msg}")
    print(f"  config SoR: {result.config_path}")
    print(f"  models dir: {result.ami_home / 'resources' / 'models'}")
    return 0


def cmd_setup_provider(
    *,
    backend: str,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    stt_backend: Optional[str] = None,
    stt_model: Optional[str] = None,
    pull: bool = False,
    ami_home: Optional[Path] = None,
) -> int:
    """Write llm/stt into config SoR; optional Ollama pull."""
    from ami.day0.provider_setup import (
        DEFAULT_OLLAMA_MODEL,
        apply_llm_provider,
        apply_stt,
        pull_ollama_model,
    )

    # Ensure home + config exist first
    cmd_setup_bootstrap(ami_home=ami_home)
    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    data = _load_raw_config(path)
    try:
        apply_llm_provider(data, backend=backend, model=model, base_url=base_url)
        if stt_backend or stt_model:
            apply_stt(data, backend=stt_backend, model=stt_model)
        else:
            apply_stt(data)  # ensure stt block exists
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    _save_raw_config(path, data)
    llm = data.get("llm") or {}
    stt = data.get("stt") or {}
    print("AMI setup provider")
    print(f"  wrote:    {path}")
    print(f"  llm:      backend={llm.get('backend')} model={llm.get('model')}")
    if llm.get("backend") == "ollama":
        print(f"  ollama:   {llm.get('ollama_base_url')}")
    print(f"  stt:      backend={stt.get('backend')} model={stt.get('model')}")
    if llm.get("backend") in ("xai", "anthropic"):
        print("  secrets:  put API key in ~/.ami/.env (ami secrets check) — values never printed")

    if pull:
        if str(llm.get("backend")) != "ollama":
            print("  pull:     skipped (only applies to ollama)")
            return 0
        m = str(llm.get("model") or model or DEFAULT_OLLAMA_MODEL)
        print(f"  pull:     {m} …")
        ok, msg = pull_ollama_model(m, openai_base_url=str(llm.get("ollama_base_url") or ""))
        print(f"  pull:     {'ok' if ok else 'FAIL'} — {msg}")
        return 0 if ok else 1
    return 0


def cmd_setup_models_list(*, ami_home: Optional[Path] = None) -> int:
    from ami.day0.provider_setup import DEFAULT_OLLAMA_OPENAI, list_ollama_models

    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    data = _load_raw_config(path)
    base = str((data.get("llm") or {}).get("ollama_base_url") or DEFAULT_OLLAMA_OPENAI)
    ok, names, detail = list_ollama_models(base)
    print("AMI models list")
    if not ok:
        print(f"  endpoint: (from config) {base}")
        print(f"  FAIL:     {detail}")
        return 1
    print(f"  endpoint: {detail}")
    if not names:
        print("  (no models — ami setup models pull llama3.2:1b)")
        return 0
    for n in names:
        print(f"  - {n}")
    return 0


def cmd_setup_models_pull(model: str, *, ami_home: Optional[Path] = None) -> int:
    from ami.day0.provider_setup import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_OPENAI, pull_ollama_model

    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    if not path.is_file():
        cmd_setup_bootstrap(ami_home=ami_home)
    data = _load_raw_config(path)
    llm = data.get("llm") or {}
    base = str(llm.get("ollama_base_url") or DEFAULT_OLLAMA_OPENAI)
    name = (model or str(llm.get("model") or DEFAULT_OLLAMA_MODEL)).strip()
    print("AMI models pull")
    print(f"  model:    {name}")
    print(f"  endpoint: {base}")
    ok, msg = pull_ollama_model(name, openai_base_url=base)
    print(f"  result:   {'ok' if ok else 'FAIL'} — {msg}")
    if ok:
        # keep config model name aligned if empty
        if not (llm.get("model")):
            llm["model"] = name
            llm.setdefault("backend", "ollama")
            llm.setdefault("ollama_base_url", base)
            data["llm"] = llm
            _save_raw_config(path, data)
            print(f"  config:   llm.model set to {name}")
    return 0 if ok else 1


def cmd_setup(
    *,
    ami_home: Optional[Path] = None,
    force_config: bool = False,
    force_env: bool = False,
    backend: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    pull: bool = False,
    doctor_after: bool = True,
) -> int:
    """
    Primary day-zero command.

    1) bootstrap dirs + config SoR + .env
    2) optional provider write + model pull
    3) doctor (default)
    """
    rc = cmd_setup_bootstrap(ami_home=ami_home, force_config=force_config, force_env=force_env)
    if rc != 0:
        return rc
    if backend:
        rc = cmd_setup_provider(
            backend=backend,
            model=model,
            base_url=base_url,
            pull=pull,
            ami_home=ami_home,
        )
        if rc != 0:
            return rc
    elif pull and model:
        rc = cmd_setup_models_pull(model, ami_home=ami_home)
        if rc != 0:
            return rc
    print("  next:     ami doctor")
    print("  run:      ami run")
    if doctor_after:
        print("")
        return cmd_doctor(ami_home=ami_home, probe=True)
    return 0


def cmd_run(*, use_release: bool = False) -> int:
    """
    Launch ami.main.

    Default: current checkout / installed package on PYTHONPATH (dev).
    --release / AMI_USE_RELEASE=1: prepend ~/.ami/releases/CURRENT to sys.path
    so the activated release tree is preferred (appliance mode).
    """
    env = os.environ.copy()
    if use_release or env.get("AMI_USE_RELEASE", "").strip().lower() in ("1", "true", "yes"):
        cfg = Config()
        current = cfg.releases_dir / "CURRENT"
        if not current.is_dir():
            print(f"No CURRENT release at {current}. Install+activate first.", file=sys.stderr)
            return 1
        # Prefer release package root (contains `ami/`)
        prev = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(current) + (os.pathsep + prev if prev else "")
        print(f"Running from release CURRENT → {current}")
        return subprocess.call([sys.executable, "-m", "ami.main"], env=env)
    return subprocess.call([sys.executable, "-m", "ami.main"], env=env)


def cmd_init(
    *,
    ami_home: Optional[Path] = None,
    force_config: bool = False,
    force_env: bool = False,
) -> int:
    """Alias for setup bootstrap (dirs + config + secrets scaffold)."""
    rc = cmd_setup_bootstrap(ami_home=ami_home, force_config=force_config, force_env=force_env)
    if rc == 0:
        print("  next: ami setup provider --backend ollama --model llama3.2:1b --pull")
        print("  then: ami doctor")
    return rc


def cmd_secrets_check(*, ami_home: Optional[Path] = None) -> int:
    """Presence-only secrets report (never prints values)."""
    from ami.day0 import secrets_status

    home = Path(ami_home) if ami_home is not None else Path.home() / ".ami"
    st = secrets_status(home / ".env")
    print("AMI secrets check")
    print(f"  env:     {st['env_path']} ({'ok' if st['exists'] else 'MISSING'})")
    keys_set = st.get("keys_set") or []
    missing = st.get("keys_missing_known") or []
    print(f"  set:     {', '.join(keys_set) if keys_set else '(none)'}")
    print(f"  missing: {', '.join(missing) if missing else '(none of known list)'}")
    print("  note:    empty values count as missing; values are never shown")
    return 0 if st["exists"] else 1


def cmd_systemd_install(
    *,
    repo_dir: Optional[Path] = None,
    display: str = ":0",
    unit_path: Optional[Path] = None,
) -> int:
    """Write user systemd unit targeting this checkout's python -m ami.cli run."""
    from ami.day0.systemd_unit import default_unit_path, write_user_unit

    root = Path(repo_dir) if repo_dir else _repo_root()
    root = root.resolve()
    venv_py = root / ".venv" / "bin" / "python"
    if venv_py.is_file():
        exec_start = f"{venv_py} -m ami.cli run"
    else:
        exec_start = f"{sys.executable} -m ami.cli run"
    path = Path(unit_path) if unit_path else default_unit_path()
    write_user_unit(
        unit_path=path,
        exec_start=exec_start,
        working_directory=str(root),
        display=display or ":0",
    )
    print(f"wrote {path}")
    print("  systemctl --user daemon-reload")
    print("  systemctl --user enable --now ami.service")
    print("  journalctl --user -u ami.service -f")
    return 0


def cmd_systemd_status(*, unit_path: Optional[Path] = None) -> int:
    from ami.day0.systemd_unit import default_unit_path

    path = Path(unit_path) if unit_path else default_unit_path()
    print(f"unit file: {path} ({'ok' if path.is_file() else 'MISSING'})")
    if path.is_file():
        # show ExecStart line only
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("ExecStart=") or line.startswith("WorkingDirectory="):
                print(f"  {line}")
    # best-effort systemctl
    r = subprocess.run(
        ["systemctl", "--user", "is-active", "ami.service"],
        capture_output=True,
        text=True,
    )
    state = (r.stdout or r.stderr or "").strip() or f"exit {r.returncode}"
    print(f"  active:   {state}")
    return 0


def cmd_directory_serve(
    *,
    host: str = "127.0.0.1",
    port: int = 4178,
    data: str = "",
    token: str = "",
    ttl: float = 3600.0,
) -> int:
    """Run Stronghold-ready neighbors directory (HTTP v1)."""
    from ami.neighbors_directory.__main__ import main as dir_main

    argv = ["--host", host, "--port", str(port), "--ttl", str(ttl)]
    if data:
        argv += ["--data", data]
    if token:
        argv += ["--token", token]
    return int(dir_main(argv))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ami.cli", description="AMI operator CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    doc = sub.add_parser("doctor", help="Health gate: config SoR, provider, models, imports")
    doc.add_argument("--ami-home", default="", help="Override AMI home (default ~/.ami or $AMI_HOME)")
    doc.add_argument("--no-probe", action="store_true", help="Skip Ollama/network probes")
    doc.add_argument("--strict", action="store_true", help="Exit 1 on warnings too")

    run_p = sub.add_parser("run", help="Run ami.main (full appliance)")
    run_p.add_argument(
        "--release",
        action="store_true",
        help="Prefer ~/.ami/releases/CURRENT on PYTHONPATH (or set AMI_USE_RELEASE=1)",
    )

    # --- setup (primary day-zero) ---
    setup_p = sub.add_parser(
        "setup",
        help="Day-zero: ensure config SoR + optional provider/models (then doctor)",
    )
    setup_sub = setup_p.add_subparsers(dest="setup_cmd", required=False)

    # bare `ami setup`
    setup_p.add_argument("--ami-home", default="", help="Override ~/.ami")
    setup_p.add_argument("--force-config", action="store_true")
    setup_p.add_argument("--force-env", action="store_true", help="Overwrite .env (DESTROYS keys)")
    setup_p.add_argument("--backend", default="", help="Also configure llm.backend (ollama|xai|anthropic)")
    setup_p.add_argument("--model", default="", help="llm.model (and pull target)")
    setup_p.add_argument("--base-url", default="", help="ollama OpenAI-compat base URL")
    setup_p.add_argument("--pull", action="store_true", help="Pull Ollama model after writing config")
    setup_p.add_argument("--no-doctor", action="store_true", help="Skip doctor at end of setup")

    sp = setup_sub.add_parser("provider", help="Set llm/stt in ami_config.yaml")
    sp.add_argument("--backend", required=True, choices=["ollama", "xai", "anthropic"])
    sp.add_argument("--model", default="")
    sp.add_argument("--base-url", default="", help="Ollama OpenAI-compat URL (…/v1)")
    sp.add_argument("--stt-backend", default="", choices=["", "local", "google"])
    sp.add_argument("--stt-model", default="")
    sp.add_argument("--pull", action="store_true", help="ollama pull after write")
    sp.add_argument("--ami-home", default="")

    sm = setup_sub.add_parser("models", help="List/pull Ollama models used by AMI")
    sm_sub = sm.add_subparsers(dest="models_cmd", required=True)
    sml = sm_sub.add_parser("list", help="List models on configured Ollama")
    sml.add_argument("--ami-home", default="")
    smp = sm_sub.add_parser("pull", help="Download model into Ollama (or HTTP /api/pull)")
    smp.add_argument("name", nargs="?", default="", help="Model name (default: config llm.model)")
    smp.add_argument("--ami-home", default="")

    plug = sub.add_parser("plugin", help="Third-party + enabled_headspaces")
    plug_sub = plug.add_subparsers(dest="plugin_cmd", required=True)
    plug_sub.add_parser("list", help="List discovered plugins + enabled flag")
    en = plug_sub.add_parser("enable", help="Add name to enabled_headspaces")
    en.add_argument("name")
    dis = plug_sub.add_parser("disable", help="Remove name from enabled_headspaces")
    dis.add_argument("name")
    inst = plug_sub.add_parser("install", help="Install from git URL or user/repo[@tag]")
    inst.add_argument("spec")
    inst.add_argument("--enable", action="store_true", help="Also enable after install")
    val = plug_sub.add_parser("validate", help="Validate a plugin directory contract")
    val.add_argument("path")

    rel = sub.add_parser("release", help="Core release plane (install/activate/rollback)")
    rel_sub = rel.add_subparsers(dest="release_cmd", required=True)
    rel_sub.add_parser("status", help="Show CURRENT/PREVIOUS/installed")
    rel_sub.add_parser("list", help="List installed release tags")
    rinst = rel_sub.add_parser("install", help="Materialize git tag into releases/<tag>")
    rinst.add_argument("tag")
    rinst.add_argument("--no-smoke", action="store_true")
    ract = rel_sub.add_parser("activate", help="Point CURRENT at an installed tag")
    ract.add_argument("tag")
    rel_sub.add_parser("rollback", help="Activate PREVIOUS release")

    dirc = sub.add_parser("directory", help="Internet neighbors directory (Stronghold host)")
    dirc_sub = dirc.add_subparsers(dest="directory_cmd", required=True)
    dserve = dirc_sub.add_parser("serve", help="Run HTTP directory on LAN/cluster")
    dserve.add_argument("--host", default=os.environ.get("AMI_DIRECTORY_HOST", "127.0.0.1"))
    dserve.add_argument("--port", type=int, default=int(os.environ.get("AMI_DIRECTORY_PORT", "4178")))
    dserve.add_argument("--data", default=os.environ.get("AMI_DIRECTORY_DATA", ""))
    dserve.add_argument("--token", default=os.environ.get("AMI_NEIGHBORS_TOKEN", ""))
    dserve.add_argument("--ttl", type=float, default=float(os.environ.get("AMI_DIRECTORY_TTL", "3600")))

    init_p = sub.add_parser("init", help="Alias: setup bootstrap only (dirs/config/.env)")
    init_p.add_argument("--force-config", action="store_true", help="Overwrite ami_config.yaml from template")
    init_p.add_argument("--force-env", action="store_true", help="Overwrite .env scaffold (DESTROYS keys)")
    init_p.add_argument("--ami-home", default="", help="Override ~/.ami (tests)")

    sec = sub.add_parser("secrets", help="Secrets file helpers (never print values)")
    sec_sub = sec.add_subparsers(dest="secrets_cmd", required=True)
    sec_sub.add_parser("check", help="Presence-only report for ~/.ami/.env")

    sd = sub.add_parser("systemd", help="User systemd unit for kiosk autostart")
    sd_sub = sd.add_subparsers(dest="systemd_cmd", required=True)
    sdi = sd_sub.add_parser("install", help="Write ~/.config/systemd/user/ami.service")
    sdi.add_argument("--repo-dir", default="", help="Checkout path (default: this repo)")
    sdi.add_argument("--display", default=os.environ.get("DISPLAY", ":0"))
    sdi.add_argument("--unit-path", default="", help="Override unit path (tests)")
    sd_sub.add_parser("status", help="Show unit file + is-active")

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.cmd == "doctor":
        home = Path(args.ami_home) if getattr(args, "ami_home", "") else None
        return cmd_doctor(
            ami_home=home,
            probe=not bool(getattr(args, "no_probe", False)),
            strict=bool(getattr(args, "strict", False)),
        )
    if args.cmd == "setup":
        home = Path(args.ami_home) if getattr(args, "ami_home", "") else None
        setup_cmd = getattr(args, "setup_cmd", None)
        if setup_cmd == "provider":
            return cmd_setup_provider(
                backend=str(args.backend),
                model=str(args.model or "") or None,
                base_url=str(args.base_url or "") or None,
                stt_backend=str(getattr(args, "stt_backend", "") or "") or None,
                stt_model=str(getattr(args, "stt_model", "") or "") or None,
                pull=bool(args.pull),
                ami_home=home if home else (Path(args.ami_home) if getattr(args, "ami_home", "") else None),
            )
        if setup_cmd == "models":
            mhome = Path(args.ami_home) if getattr(args, "ami_home", "") else None
            if args.models_cmd == "list":
                return cmd_setup_models_list(ami_home=mhome)
            if args.models_cmd == "pull":
                return cmd_setup_models_pull(str(args.name or ""), ami_home=mhome)
        # bare setup
        return cmd_setup(
            ami_home=home,
            force_config=bool(getattr(args, "force_config", False)),
            force_env=bool(getattr(args, "force_env", False)),
            backend=str(getattr(args, "backend", "") or "") or None,
            model=str(getattr(args, "model", "") or "") or None,
            base_url=str(getattr(args, "base_url", "") or "") or None,
            pull=bool(getattr(args, "pull", False)),
            doctor_after=not bool(getattr(args, "no_doctor", False)),
        )
    if args.cmd == "run":
        return cmd_run(use_release=bool(getattr(args, "release", False)))
    if args.cmd == "plugin":
        if args.plugin_cmd == "list":
            return cmd_plugin_list()
        if args.plugin_cmd == "enable":
            return cmd_plugin_enable(args.name)
        if args.plugin_cmd == "disable":
            return cmd_plugin_disable(args.name)
        if args.plugin_cmd == "install":
            return cmd_plugin_install(args.spec, enable=bool(args.enable))
        if args.plugin_cmd == "validate":
            return cmd_plugin_validate(args.path)
    if args.cmd == "release":
        if args.release_cmd == "status":
            return cmd_release_status()
        if args.release_cmd == "list":
            return cmd_release_list()
        if args.release_cmd == "install":
            return cmd_release_install(args.tag, no_smoke=bool(args.no_smoke))
        if args.release_cmd == "activate":
            return cmd_release_activate(args.tag)
        if args.release_cmd == "rollback":
            return cmd_release_rollback()
    if args.cmd == "directory":
        if args.directory_cmd == "serve":
            return cmd_directory_serve(
                host=str(args.host),
                port=int(args.port),
                data=str(args.data or ""),
                token=str(args.token or ""),
                ttl=float(args.ttl),
            )
    if args.cmd == "init":
        home = Path(args.ami_home) if getattr(args, "ami_home", "") else None
        return cmd_init(
            ami_home=home,
            force_config=bool(getattr(args, "force_config", False)),
            force_env=bool(getattr(args, "force_env", False)),
        )
    if args.cmd == "secrets":
        if args.secrets_cmd == "check":
            return cmd_secrets_check()
    if args.cmd == "systemd":
        if args.systemd_cmd == "install":
            rd = Path(args.repo_dir) if getattr(args, "repo_dir", "") else None
            up = Path(args.unit_path) if getattr(args, "unit_path", "") else None
            return cmd_systemd_install(
                repo_dir=rd,
                display=str(getattr(args, "display", None) or ":0"),
                unit_path=up,
            )
        if args.systemd_cmd == "status":
            return cmd_systemd_status()
    parser.error(f"unknown command: {args.cmd}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
