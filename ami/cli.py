"""AMI operator CLI (Python-first) — primary kiosk launcher surface.

Config SoR: ~/.ami/ami_config.yaml  (or $AMI_HOME/ami_config.yaml)
Releases:  ~/.ami/releases/{CURRENT,PREVIOUS,<tag>/}
Plugins:   ~/.ami/plugins/<id>/
Secrets:   ~/.ami/.env
Models:    ~/.ami/resources/models/  (+ Ollama library for LLM weights)
Sync:      config.sync + AMI_SYNC_TOKEN (multi-device headspace link)

Standard day-zero (Process A — every custom device):
  python -m ami.cli setup --profile glass --pull
  python -m ami.cli doctor

Pieces:
  python -m ami.cli setup device --profile glass
  python -m ami.cli setup provider --backend ollama --model llama3.2:1b --pull
  python -m ami.cli setup models pull llama3.2:1b
  python -m ami.cli setup sync --provider none
  python -m ami.cli setup sync --provider cloud --url https://sync.example/v1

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


def _sync_headspaces_block(data: Dict[str, Any]) -> None:
    """Keep headspaces.enabled / entry mirrors aligned with flat lists."""
    enabled = _enabled_list(data)
    entry_raw = data.get("entry_headspaces") or []
    entry = [str(x) for x in entry_raw] if isinstance(entry_raw, list) else []
    hs = dict(data.get("headspaces") or {})
    hs["enabled"] = list(enabled)
    if entry:
        hs["entry"] = list(entry)
    if hs.get("sync") is not None:
        hs["sync"] = [str(x) for x in (hs.get("sync") or []) if str(x) in enabled]
    data["headspaces"] = hs


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _template_path() -> Path:
    from ami.day0.paths import find_repo_template

    return find_repo_template(_repo_root())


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
        _sync_headspaces_block(data)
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
    entry = data.get("entry_headspaces")
    if isinstance(entry, list) and key in entry:
        data["entry_headspaces"] = [x for x in entry if x != key]
    _sync_headspaces_block(data)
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

    critical_fail = False
    any_fail = False

    _raw_device = data.get("device")
    device: Dict[str, Any] = _raw_device if isinstance(_raw_device, dict) else {}
    print(f"  profile:    {device.get('profile') or '(unset — ami setup --profile glass)'}")
    planned = device.get("planned_headspaces") or []
    if isinstance(planned, list) and planned:
        print(f"  planned:    {', '.join(str(x) for x in planned)}")

    _raw_hs = data.get("headspaces")
    hs_block: Dict[str, Any] = _raw_hs if isinstance(_raw_hs, dict) else {}
    if hs_block.get("sync"):
        print(f"  hs.sync:    {', '.join(str(x) for x in (hs_block.get('sync') or []))}")
    # Keep flat enabled_headspaces aligned with headspaces.enabled when both set
    hs_en = hs_block.get("enabled")
    if isinstance(hs_en, list) and hs_en and [str(x) for x in hs_en] != list(enabled):
        print("  WARN:       headspaces.enabled != enabled_headspaces (re-run ami config --profile glass)")
        any_fail = True

    _raw_audio = data.get("audio")
    audio: Dict[str, Any] = _raw_audio if isinstance(_raw_audio, dict) else {}
    if audio:
        print(
            f"  audio.in:   index={audio.get('input_device_index')} "
            f"name={audio.get('input_device_name') or '(default)'}"
        )
        print(
            f"  audio.out:  index={audio.get('output_device_index')} "
            f"name={audio.get('output_device_name') or '(default)'}"
        )
    else:
        print("  audio:      (unset — ami config audio --list)")

    _raw_sync = data.get("sync")
    sync: Dict[str, Any] = _raw_sync if isinstance(_raw_sync, dict) else {}
    print(
        f"  sync:       provider={sync.get('provider', '(unset)')} "
        f"endpoint={sync.get('endpoint') or '(none)'}"
    )
    from ami.day0.device_setup import validate_device_headspaces, validate_sync_config

    for e in validate_sync_config(data if sync else {"sync": {"provider": "none"}}):
        print(f"  WARN:       {e}")
        any_fail = True

    discoverable: List[str] = []
    try:
        from ami.core.registry import PluginCache

        cache = PluginCache.load_from_plugin_dir(_repo_root() / "ami" / "builtin", home / "plugins")
        discoverable = sorted(cache.names)
    except Exception:
        discoverable = []

    hs_errs = validate_device_headspaces(data, discoverable=discoverable or None)
    # Missing organs on portable profiles are warnings only (not critical).
    for e in hs_errs:
        print(f"  WARN:       {e}")
        any_fail = True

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
    # Cloud sync wants token present (warn only)
    if str(sync.get("provider") or "").lower() == "cloud":
        token_env = str(sync.get("token_env") or "AMI_SYNC_TOKEN")
        if token_env not in set(keys_set if isinstance(keys_set, list) else []):
            print(f"  WARN:       sync cloud missing {token_env} in .env (value never shown)")
            any_fail = True

    # Provider / models
    print("  --- provider ---")
    report = diagnose_provider(data, ami_home=home, probe_network=probe)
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
        print("  hint:       ami setup --profile glass --pull && ami doctor")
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
    open_console: bool = False,
    api_key: Optional[str] = None,
) -> int:
    """Write llm/stt into config.yaml; optional API key to .env; optional Ollama pull. No sudo."""
    from ami.day0.provider_setup import (
        DEFAULT_OLLAMA_MODEL,
        apply_llm_provider,
        apply_stt,
        pull_ollama_model,
    )
    from ami.day0.providers import get_provider, open_provider_console, write_env_key

    cmd_setup_bootstrap(ami_home=ami_home)
    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    data = _load_raw_config(path)
    try:
        spec = get_provider(backend)
        apply_llm_provider(
            data,
            backend=backend,
            model=model or spec.default_model,
            base_url=base_url,
        )
        if stt_backend or stt_model:
            apply_stt(data, backend=stt_backend, model=stt_model)
        else:
            apply_stt(data)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    _save_raw_config(path, data)
    llm = data.get("llm") or {}
    stt = data.get("stt") or {}
    print("AMI config provider")
    print(f"  wrote:    {path}")
    print(f"  llm:      backend={llm.get('backend')} model={llm.get('model')}")
    if llm.get("backend") == "ollama":
        print(f"  ollama:   {llm.get('ollama_base_url')}")
    print(f"  stt:      backend={stt.get('backend')} model={stt.get('model')}")

    if open_console:
        url = open_provider_console(backend)
        print(f"  console:  {url}  (browser OAuth/login → create API key)")

    if api_key and spec.env_key:
        write_env_key(home / ".env", spec.env_key, api_key)
        print(f"  secrets:  {spec.env_key} set in .env (value not shown)")
    elif llm.get("backend") in ("xai", "anthropic", "openai"):
        print(
            f"  secrets:  put {spec.env_key} in ~/.ami/.env "
            f"or: ami config provider --backend {backend} --api-key '…'"
        )
        print(f"  notes:    {spec.notes}")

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


def cmd_install(*, skip_apt: bool = False, branch: str = "prod", with_stt: bool = True) -> int:
    """
    Layer 1 — Install (may use sudo for apt only).

    Invokes repo rpi_install.sh / install path. Does NOT write AMI config.
    After install: run `ami config` (no sudo).
    """
    script = _repo_root() / "rpi_install.sh"
    if not script.is_file():
        print(f"error: missing {script}", file=sys.stderr)
        return 2
    env = os.environ.copy()
    env["AMI_BRANCH"] = branch or "prod"
    env["AMI_REQUIRE_PI"] = env.get("AMI_REQUIRE_PI", "0")  # allow non-Pi desk install via CLI
    if skip_apt:
        env["AMI_SKIP_APT"] = "1"
    env["AMI_WITH_STT"] = "1" if with_stt else "0"
    print("AMI install (Layer 1 — system deps may need sudo apt)")
    print(f"  script:  {script}")
    print(f"  branch:  {env['AMI_BRANCH']}")
    print("  next:    ami config --profile glass   # no sudo — providers + headspaces")
    return subprocess.call(["bash", str(script)], env=env)


def cmd_config_audio(
    *,
    list_only: bool = False,
    input_index: Optional[int] = None,
    output_index: Optional[int] = None,
    input_name: Optional[str] = None,
    output_name: Optional[str] = None,
    test_mic: bool = False,
    test_speaker: bool = False,
    test_both: bool = False,
    seconds: Optional[float] = None,
    frequency_hz: Optional[float] = None,
    save_wav: Optional[str] = None,
    ami_home: Optional[Path] = None,
) -> int:
    """List/set USB devices or run mic/speaker self-tests. No sudo."""
    from ami.day0.audio_setup import (
        apply_audio_config,
        list_audio_devices,
        match_device_by_name,
    )

    # --- hardware self-tests ---
    if test_mic or test_speaker or test_both:
        home = _resolve_ami_home(ami_home)
        path = _config_path(home)
        data = _load_raw_config(path) if path.is_file() else {}
        audio_cfg = data.get("audio") if isinstance(data.get("audio"), dict) else {}
        from ami.day0.audio_test import test_mic as run_mic
        from ami.day0.audio_test import test_speaker as run_spk

        do_mic = test_mic or test_both
        do_spk = test_speaker or test_both
        sec = float(seconds) if seconds is not None else None
        rc = 0
        print("AMI audio test")
        print(f"  config: {path if path.is_file() else '(none — using defaults)'}")
        if isinstance(audio_cfg, dict):
            print(
                f"  devices: in={audio_cfg.get('input_device_index')} "
                f"({audio_cfg.get('input_device_name') or 'default'}) "
                f"out={audio_cfg.get('output_device_index')} "
                f"({audio_cfg.get('output_device_name') or 'default'})"
            )
        if do_spk:
            spk_sec = sec if sec is not None else 0.8
            hz = float(frequency_hz) if frequency_hz is not None else 440.0
            print(f"  speaker: playing {hz:.0f} Hz for {spk_sec:.1f}s …")
            r = run_spk(audio_cfg if isinstance(audio_cfg, dict) else {}, seconds=spk_sec, frequency_hz=hz)
            print(f"  speaker: {'OK' if r.ok else 'FAIL'} index={r.device_index} — {r.detail}")
            if not r.ok:
                rc = 1
        if do_mic:
            mic_sec = sec if sec is not None else 2.0
            save = save_wav
            if save is None and path.is_file():
                # default capture under ami home logs
                save = str(home / "logs" / "mic-test.wav")
            print(f"  mic:     capturing {mic_sec:.1f}s — speak now …")
            r = run_mic(
                audio_cfg if isinstance(audio_cfg, dict) else {},
                seconds=mic_sec,
                save_path=save,
            )
            print(
                f"  mic:     {'OK' if r.ok else 'FAIL'} index={r.device_index} "
                f"peak={r.peak:.3f} rms={r.rms:.3f} — {r.detail}"
            )
            if r.wav_path:
                print(f"  mic wav: {r.wav_path}")
            if not r.ok:
                rc = 1
            elif r.rms < 0.005 and r.peak < 0.02:
                # opened OK but silent — soft fail so doctor-style gate can notice
                print("  mic:     WARN near-silent (still exit 0; check USB/gain)")
        if rc == 0:
            print("  result:  PASS")
        else:
            print("  result:  FAIL")
        return rc

    if list_only or (
        input_index is None
        and output_index is None
        and not (input_name or "").strip()
        and not (output_name or "").strip()
    ):
        ok, devices, err = list_audio_devices()
        print("AMI config audio — devices")
        if not ok:
            print(f"  FAIL: {err}")
            return 1
        print("  INPUTS:")
        for d in devices:
            if d.is_input:
                print(f"    [{d.index}] {d.name}  api={d.host_api}  rate~{d.default_sample_rate}")
        print("  OUTPUTS:")
        for d in devices:
            if d.is_output:
                print(f"    [{d.index}] {d.name}  api={d.host_api}  rate~{d.default_sample_rate}")
        print("  set:  ami config audio --input-index N --output-index M")
        print("  or:   ami config audio --input-name USB --output-name USB")
        print("  test: ami config audio --test-mic")
        print("        ami config audio --test-speaker")
        print("        ami config audio --test")
        if list_only:
            return 0

    cmd_setup_bootstrap(ami_home=ami_home)
    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    data = _load_raw_config(path)

    in_idx = input_index
    out_idx = output_index
    if (input_name or "").strip() or (output_name or "").strip():
        ok, devices, err = list_audio_devices()
        if not ok:
            print(f"error: {err}", file=sys.stderr)
            return 1
        if (input_name or "").strip():
            m = match_device_by_name(devices, input_name or "", want_input=True)
            if not m:
                print(f"error: no input device matching {input_name!r}", file=sys.stderr)
                return 2
            in_idx = m.index
        if (output_name or "").strip():
            m = match_device_by_name(devices, output_name or "", want_output=True)
            if not m:
                print(f"error: no output device matching {output_name!r}", file=sys.stderr)
                return 2
            out_idx = m.index

    apply_audio_config(
        data,
        input_index=in_idx,
        output_index=out_idx,
        input_name=input_name or None,
        output_name=output_name or None,
    )
    _save_raw_config(path, data)
    audio = data.get("audio") or {}
    print("AMI config audio")
    print(f"  wrote: {path}")
    print(f"  input_device_index:  {audio.get('input_device_index')}")
    print(f"  output_device_index: {audio.get('output_device_index')}")
    print(f"  input_device_name:   {audio.get('input_device_name') or '(none)'}")
    print(f"  output_device_name:  {audio.get('output_device_name') or '(none)'}")
    print("  test: ami config audio --test-mic | --test-speaker | --test")
    return 0


def cmd_config_show(*, ami_home: Optional[Path] = None) -> int:
    """Show active config path + headspace/provider summary (no secrets)."""
    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    data = _load_raw_config(path)
    llm = data.get("llm") or {}
    device = data.get("device") or {}
    audio = data.get("audio") or {}
    hs = data.get("headspaces") or {}
    print("AMI config (no sudo)")
    print(f"  ami_home:  {home}")
    print(f"  config:    {path} ({'ok' if path.is_file() else 'MISSING'})")
    print(f"  env:       {home / '.env'}")
    print(f"  profile:   {device.get('profile') if isinstance(device, dict) else '(unset)'}")
    print(f"  enabled:   {', '.join(_enabled_list(data)) or '(none)'}")
    print(f"  entry:     {', '.join(str(x) for x in (data.get('entry_headspaces') or []))}")
    if isinstance(hs, dict) and hs.get("sync"):
        print(f"  hs.sync:   {', '.join(str(x) for x in hs.get('sync') or [])}")
    print(f"  llm:       {llm.get('backend')} / {llm.get('model')}")
    if isinstance(audio, dict):
        print(f"  audio.in:  index={audio.get('input_device_index')} name={audio.get('input_device_name') or '(default)'}")
        print(f"  audio.out: index={audio.get('output_device_index')} name={audio.get('output_device_name') or '(default)'}")
    print(f"  data:      {home / 'data'}/<headspace>/")
    print(f"  receipts:  {home / 'conversations'}/")
    print(f"  logs:      {home / 'logs'}/")
    return 0 if path.is_file() else 1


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


def cmd_setup_device(
    *,
    profile: str,
    ami_home: Optional[Path] = None,
    only_shipped: Optional[bool] = None,
    set_models: bool = True,
) -> int:
    """Process A piece: write device.profile + headspaces (+ model defaults)."""
    from ami.day0.device_setup import (
        apply_device_profile,
        ensure_headspace_data_dirs,
        get_profile,
    )

    cmd_setup_bootstrap(ami_home=ami_home)
    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    data = _load_raw_config(path)
    try:
        apply_device_profile(data, profile, only_shipped=only_shipped, set_models=set_models)
        prof = get_profile(profile)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    _save_raw_config(path, data)
    enabled = _enabled_list(data)
    created = ensure_headspace_data_dirs(home, enabled)
    llm = data.get("llm") or {}
    stt = data.get("stt") or {}
    sync = data.get("sync") or {}
    print("AMI setup device")
    print(f"  profile:  {prof.id} — {prof.description}")
    print(f"  wrote:    {path}")
    print(f"  enabled:  {', '.join(enabled)}")
    print(f"  entry:    {', '.join(str(x) for x in (data.get('entry_headspaces') or []))}")
    print(f"  planned:  {', '.join(str(x) for x in (data.get('device') or {}).get('planned_headspaces') or [])}")
    print(f"  llm:      {llm.get('backend')} / {llm.get('model')}")
    print(f"  stt:      {stt.get('backend')} / {stt.get('model')}")
    print(f"  sync:     provider={sync.get('provider')} endpoint={sync.get('endpoint') or '(none)'}")
    if created:
        print(f"  data:     created {', '.join(created)}")
    else:
        print(f"  data:     ok under {home / 'data'}")
    return 0


def cmd_setup_sync(
    *,
    provider: str,
    url: Optional[str] = None,
    token_env: Optional[str] = None,
    ami_home: Optional[Path] = None,
) -> int:
    """Process B: configure multi-device headspace sync provider."""
    from ami.day0.device_setup import apply_sync_provider, validate_sync_config

    cmd_setup_bootstrap(ami_home=ami_home)
    home = _resolve_ami_home(ami_home)
    path = _config_path(home)
    data = _load_raw_config(path)
    try:
        apply_sync_provider(
            data,
            provider=provider,
            endpoint=url,
            token_env=token_env,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    errs = validate_sync_config(data)
    _save_raw_config(path, data)
    sync = data.get("sync") or {}
    print("AMI setup sync")
    print(f"  wrote:     {path}")
    print(f"  provider:  {sync.get('provider')}")
    print(f"  endpoint:  {sync.get('endpoint') or '(none)'}")
    print(f"  token_env: {sync.get('token_env')}")
    print(f"  scope:     {', '.join(str(x) for x in (sync.get('scope') or []))}")
    if str(sync.get("provider")) == "cloud":
        print("  secrets:   set AMI_SYNC_TOKEN in ~/.ami/.env (never printed)")
    if str(sync.get("provider")) == "lan":
        print("  note:      LAN sync talks to household keep/directory — no cloud required")
    for e in errs:
        print(f"  WARN:      {e}")
    return 1 if errs else 0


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
    profile: Optional[str] = None,
    sync_provider: Optional[str] = None,
    sync_url: Optional[str] = None,
) -> int:
    """
    Standard day-zero (Process A).

    1) bootstrap dirs + config SoR + .env
    2) device profile → headspaces + model defaults (default profile: glass)
    3) optional provider override + model pull
    4) optional sync provider (Process B can also run later)
    5) doctor (default)
    """
    from ami.day0.device_setup import DEFAULT_PROFILE

    rc = cmd_setup_bootstrap(ami_home=ami_home, force_config=force_config, force_env=force_env)
    if rc != 0:
        return rc

    # Always apply a device profile so headspaces are standardized on first setup.
    prof = (profile or DEFAULT_PROFILE).strip() or DEFAULT_PROFILE
    rc = cmd_setup_device(profile=prof, ami_home=ami_home, set_models=True)
    if rc != 0:
        return rc

    if backend:
        rc = cmd_setup_provider(
            backend=backend,
            model=model,
            base_url=base_url,
            pull=False,
            ami_home=ami_home,
        )
        if rc != 0:
            return rc

    if sync_provider:
        rc = cmd_setup_sync(
            provider=sync_provider,
            url=sync_url,
            ami_home=ami_home,
        )
        if rc != 0:
            return rc

    if pull:
        # Pull configured (or override) Ollama model — standard model download step.
        home = _resolve_ami_home(ami_home)
        data = _load_raw_config(_config_path(home))
        llm = data.get("llm") or {}
        if str(llm.get("backend") or "ollama") == "ollama":
            target = (model or str(llm.get("model") or "")).strip()
            rc = cmd_setup_models_pull(target, ami_home=ami_home)
            if rc != 0:
                return rc
        else:
            print("  pull:     skipped (llm.backend is not ollama)")

    print("  next:     ami setup sync --provider lan|cloud   # multi-device (optional)")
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
        print("  next: ami setup --profile glass --pull")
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

    # --- config (no sudo) primary; setup = alias ---
    def _add_config_surface(name: str, help_text: str) -> None:
        cfg_p = sub.add_parser(name, help=help_text)
        cfg_sub = cfg_p.add_subparsers(dest="setup_cmd", required=False)
        cfg_p.add_argument("--ami-home", default="", help="Override ~/.ami")
        cfg_p.add_argument("--force-config", action="store_true")
        cfg_p.add_argument("--force-env", action="store_true", help="Overwrite .env (DESTROYS keys)")
        cfg_p.add_argument(
            "--profile",
            default="",
            help="Device profile: glass|desk|keep|pocket|kids (default glass)",
        )
        cfg_p.add_argument(
            "--backend",
            default="",
            help="Override llm.backend (xai|openai|anthropic|ollama)",
        )
        cfg_p.add_argument("--model", default="", help="llm.model (and ollama pull target)")
        cfg_p.add_argument("--base-url", default="", help="ollama OpenAI-compat base URL")
        cfg_p.add_argument("--pull", action="store_true", help="Pull Ollama model after profile write")
        cfg_p.add_argument("--sync-provider", default="", choices=["", "none", "lan", "cloud"])
        cfg_p.add_argument("--sync-url", default="", help="sync.endpoint for lan|cloud")
        cfg_p.add_argument("--no-doctor", action="store_true", help="Skip doctor at end")

        sd = cfg_sub.add_parser("device", help="Apply profile headspaces + model defaults")
        sd.add_argument("--profile", required=True, choices=["glass", "desk", "keep", "pocket", "kids"])
        sd.add_argument("--only-shipped", action="store_true")
        sd.add_argument("--portable", action="store_true")
        sd.add_argument("--ami-home", default="")

        sp = cfg_sub.add_parser("provider", help="Set llm/stt + optional API key (writes config.yaml + .env)")
        sp.add_argument("--backend", required=True, choices=["ollama", "xai", "anthropic", "openai"])
        sp.add_argument("--model", default="")
        sp.add_argument("--base-url", default="", help="Ollama OpenAI-compat URL (…/v1)")
        sp.add_argument("--stt-backend", default="", choices=["", "local", "google"])
        sp.add_argument("--stt-model", default="")
        sp.add_argument("--pull", action="store_true", help="ollama pull after write")
        sp.add_argument(
            "--open-console",
            action="store_true",
            help="Open provider console in browser (OAuth/login → create API key)",
        )
        sp.add_argument(
            "--api-key",
            default="",
            help="Write provider API key into ~/.ami/.env (never printed back)",
        )
        sp.add_argument("--ami-home", default="")

        sm = cfg_sub.add_parser("models", help="List/pull Ollama models")
        sm_sub = sm.add_subparsers(dest="models_cmd", required=True)
        sml = sm_sub.add_parser("list")
        sml.add_argument("--ami-home", default="")
        smp = sm_sub.add_parser("pull")
        smp.add_argument("name", nargs="?", default="")
        smp.add_argument("--ami-home", default="")

        ss = cfg_sub.add_parser("sync", help="Multi-device headspace sync provider")
        ss.add_argument("--provider", required=True, choices=["none", "lan", "cloud"])
        ss.add_argument("--url", default="")
        ss.add_argument("--token-env", default="")
        ss.add_argument("--ami-home", default="")

        au = cfg_sub.add_parser("audio", help="USB/PortAudio mic+speaker selection + hardware tests → config.yaml audio")
        au.add_argument("--list", action="store_true", help="List input/output devices")
        au.add_argument("--input-index", type=int, default=-1, help="PortAudio input device index")
        au.add_argument("--output-index", type=int, default=-1, help="PortAudio output device index")
        au.add_argument("--input-name", default="", help="Substring match USB mic name")
        au.add_argument("--output-name", default="", help="Substring match USB speaker name")
        au.add_argument("--test-mic", action="store_true", help="Capture N seconds from configured mic; print levels")
        au.add_argument("--test-speaker", action="store_true", help="Play a short tone on configured speaker")
        au.add_argument("--test", action="store_true", help="Run speaker then mic self-test")
        au.add_argument("--seconds", type=float, default=-1.0, help="Duration for tests (mic default 2s, speaker 0.8s)")
        au.add_argument("--hz", type=float, default=-1.0, help="Speaker test tone frequency (default 440)")
        au.add_argument("--save", default="", help="Mic test WAV path (default ~/.ami/logs/mic-test.wav)")
        au.add_argument("--ami-home", default="")

        sh = cfg_sub.add_parser("show", help="Show active config paths + headspaces (no secrets)")
        sh.add_argument("--ami-home", default="")

    _add_config_surface(
        "config",
        "AMI device config (NO sudo): profile headspaces + providers → ~/.ami/config.yaml",
    )
    _add_config_surface(
        "setup",
        "Alias of `ami config` (same no-sudo device configuration)",
    )

    inst = sub.add_parser(
        "install",
        help="Layer 1 system install (may sudo apt via rpi_install.sh). Does NOT write AMI config.",
    )
    inst.add_argument("--skip-apt", action="store_true", help="Skip sudo apt (deps already present)")
    inst.add_argument("--branch", default="prod", help="Git branch to install (default prod)")
    inst.add_argument("--no-stt", action="store_true", help="Skip faster-whisper extra")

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
    if args.cmd in ("setup", "config"):
        home = Path(args.ami_home) if getattr(args, "ami_home", "") else None
        setup_cmd = getattr(args, "setup_cmd", None)
        if setup_cmd == "show":
            return cmd_config_show(ami_home=home)
        if setup_cmd == "audio":
            in_i = getattr(args, "input_index", -1)
            out_i = getattr(args, "output_index", -1)
            sec = getattr(args, "seconds", -1.0)
            hz = getattr(args, "hz", -1.0)
            save = str(getattr(args, "save", "") or "").strip()
            return cmd_config_audio(
                list_only=bool(getattr(args, "list", False)),
                input_index=None if in_i is None or int(in_i) < 0 else int(in_i),
                output_index=None if out_i is None or int(out_i) < 0 else int(out_i),
                input_name=str(getattr(args, "input_name", "") or "") or None,
                output_name=str(getattr(args, "output_name", "") or "") or None,
                test_mic=bool(getattr(args, "test_mic", False)),
                test_speaker=bool(getattr(args, "test_speaker", False)),
                test_both=bool(getattr(args, "test", False)),
                seconds=None if sec is None or float(sec) < 0 else float(sec),
                frequency_hz=None if hz is None or float(hz) < 0 else float(hz),
                save_wav=save or None,
                ami_home=home,
            )
        if setup_cmd == "device":
            only = True if getattr(args, "only_shipped", False) else None
            if getattr(args, "portable", False):
                only = False
            return cmd_setup_device(
                profile=str(args.profile),
                ami_home=home,
                only_shipped=only,
            )
        if setup_cmd == "sync":
            return cmd_setup_sync(
                provider=str(args.provider),
                url=str(getattr(args, "url", "") or "") or None,
                token_env=str(getattr(args, "token_env", "") or "") or None,
                ami_home=home,
            )
        if setup_cmd == "provider":
            return cmd_setup_provider(
                backend=str(args.backend),
                model=str(args.model or "") or None,
                base_url=str(args.base_url or "") or None,
                stt_backend=str(getattr(args, "stt_backend", "") or "") or None,
                stt_model=str(getattr(args, "stt_model", "") or "") or None,
                pull=bool(args.pull),
                ami_home=home,
                open_console=bool(getattr(args, "open_console", False)),
                api_key=str(getattr(args, "api_key", "") or "") or None,
            )
        if setup_cmd == "models":
            mhome = Path(args.ami_home) if getattr(args, "ami_home", "") else None
            if args.models_cmd == "list":
                return cmd_setup_models_list(ami_home=mhome)
            if args.models_cmd == "pull":
                return cmd_setup_models_pull(str(args.name or ""), ami_home=mhome)
        # bare config/setup — glass profile + provider defaults
        return cmd_setup(
            ami_home=home,
            force_config=bool(getattr(args, "force_config", False)),
            force_env=bool(getattr(args, "force_env", False)),
            backend=str(getattr(args, "backend", "") or "") or None,
            model=str(getattr(args, "model", "") or "") or None,
            base_url=str(getattr(args, "base_url", "") or "") or None,
            pull=bool(getattr(args, "pull", False)),
            doctor_after=not bool(getattr(args, "no_doctor", False)),
            profile=str(getattr(args, "profile", "") or "") or None,
            sync_provider=str(getattr(args, "sync_provider", "") or "") or None,
            sync_url=str(getattr(args, "sync_url", "") or "") or None,
        )
    if args.cmd == "install":
        return cmd_install(
            skip_apt=bool(getattr(args, "skip_apt", False)),
            branch=str(getattr(args, "branch", "prod") or "prod"),
            with_stt=not bool(getattr(args, "no_stt", False)),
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
