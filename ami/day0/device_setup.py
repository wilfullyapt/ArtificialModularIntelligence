"""Standard device setup: headspace profiles + sync provider contract.

This module is the SoR other AMI-family SKUs should mirror. Config keys:

  device.profile: glass | desk | keep | pocket | kids
  enabled_headspaces / entry_headspaces
  sync.provider: none | lan | cloud
  sync.endpoint / sync.token_env / sync.scope

Process A — on device after repo download:
  bootstrap → apply profile (headspaces + model defaults) → pull models → doctor

Process B — multi-device link (user pairs to household sync):
  setup sync --provider lan|cloud --url …
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Profiles (family-standard; glass is the AMI monorepo day-0 default)
# ---------------------------------------------------------------------------

# Headspaces that exist as loadable builtins in *this* monorepo today.
SHIPPED_BUILTIN_HEADSPACES: Tuple[str, ...] = (
    "corespace",
    "markdown",
    "neighbors",
    "keeper",
    "hearth",
    "teacher",
    "media",
    "company",
)

DEFAULT_PROFILE = "glass"

# planned_* = product north star (may not load until organs ship).
# enabled = what setup writes into enabled_headspaces for day-0 boot.
# For glass/desk we only enable shipped plugins so first boot never fails closed
# on missing packages. Keep/pocket/kids write full intent lists (portable YAML
# for sibling repos; doctor warns on missing discovery in this tree).


@dataclass(frozen=True)
class DeviceProfile:
    id: str
    description: str
    enabled_headspaces: Tuple[str, ...]
    entry_headspaces: Tuple[str, ...]
    planned_headspaces: Tuple[str, ...] = ()
    llm_backend: str = "ollama"
    llm_model: str = "llama3.2:1b"
    stt_backend: str = "local"
    stt_model: str = "tiny"
    default_sync_provider: str = "none"


DEVICE_PROFILES: Dict[str, DeviceProfile] = {
    "glass": DeviceProfile(
        id="glass",
        description="Magic Mirror / Alexa-competitor wall glass (AMI monorepo production default)",
        enabled_headspaces=(
            "corespace",
            "markdown",
            "neighbors",
            "keeper",
            "hearth",
            "teacher",
        ),
        entry_headspaces=("corespace",),
        planned_headspaces=(
            "corespace",
            "markdown",
            "neighbors",
            "keeper",
            "hearth",
            "teacher",
        ),
        # Glass production: cloud xAI by default (API key via ami config provider)
        llm_backend="xai",
        llm_model="grok-2-latest",
        stt_model="tiny",
        default_sync_provider="none",
    ),
    "desk": DeviceProfile(
        id="desk",
        description="Builder desk SKU (optional company/builder when present)",
        enabled_headspaces=("corespace", "markdown", "neighbors", "company"),
        entry_headspaces=("corespace",),
        planned_headspaces=(
            "corespace",
            "markdown",
            "neighbors",
            "keeper",
            "builder",
            "company",
        ),
        llm_model="llama3.2:1b",
        default_sync_provider="none",
    ),
    "keep": DeviceProfile(
        id="keep",
        description="AMI-Stronghold Proxmox + AI keep (portable profile)",
        enabled_headspaces=(
            "corespace",
            "markdown",
            "neighbors",
            "keeper",
            "hearth",
            "teacher",
            "ward",
            "forge",
        ),
        entry_headspaces=("corespace",),
        planned_headspaces=(
            "corespace",
            "markdown",
            "neighbors",
            "keeper",
            "hearth",
            "teacher",
            "ward",
            "forge",
        ),
        llm_model="llama3.1:8b",
        stt_model="small",
        default_sync_provider="lan",
    ),
    "pocket": DeviceProfile(
        id="pocket",
        description="mobile-ami parent/personal handheld (portable profile)",
        enabled_headspaces=(
            "corespace",
            "markdown",
            "neighbors",
            "keeper",
            "hearth",
            "courier",
        ),
        entry_headspaces=("corespace",),
        planned_headspaces=(
            "corespace",
            "markdown",
            "neighbors",
            "keeper",
            "hearth",
            "courier",
        ),
        llm_model="llama3.2:1b",
        stt_model="tiny",
        default_sync_provider="lan",
    ),
    "kids": DeviceProfile(
        id="kids",
        description="AMI-Kids screenless child (portable profile)",
        enabled_headspaces=("corespace", "teacher", "neighbors", "keeper"),
        entry_headspaces=("teacher",),
        planned_headspaces=("corespace", "teacher", "neighbors", "keeper"),
        llm_model="llama3.2:1b",
        stt_model="tiny",
        default_sync_provider="lan",
    ),
}

SYNC_PROVIDERS = ("none", "lan", "cloud")
DEFAULT_SYNC_TOKEN_ENV = "AMI_SYNC_TOKEN"
DEFAULT_SYNC_SCOPE = ("headspaces", "skills", "markdown", "hearth")


def list_profile_ids() -> List[str]:
    return sorted(DEVICE_PROFILES.keys())


def get_profile(profile_id: str) -> DeviceProfile:
    key = (profile_id or "").strip().lower()
    if key not in DEVICE_PROFILES:
        raise ValueError(
            f"unknown device profile '{profile_id}' "
            f"(want: {', '.join(list_profile_ids())})"
        )
    return DEVICE_PROFILES[key]


def apply_device_profile(
    data: Dict[str, Any],
    profile_id: str,
    *,
    only_shipped: Optional[bool] = None,
    set_models: bool = True,
    set_sync_default: bool = True,
) -> Dict[str, Any]:
    """Write device.profile + headspaces (+ optional model/sync defaults)."""
    profile = get_profile(profile_id)

    # Glass/desk: never enable missing builtins on this monorepo.
    # Keep/pocket/kids: write portable intent (sibling repos implement organs).
    if only_shipped is None:
        only_shipped = profile.id in ("glass", "desk")

    enabled = list(profile.enabled_headspaces)
    entry = list(profile.entry_headspaces)
    if only_shipped:
        shipped = set(SHIPPED_BUILTIN_HEADSPACES)
        enabled = [h for h in enabled if h in shipped]
        entry = [h for h in entry if h in shipped]
        if not entry and "corespace" in enabled:
            entry = ["corespace"]
        if not enabled:
            enabled = ["corespace", "markdown", "neighbors"]
            entry = ["corespace"]

    # entry ⊆ enabled
    entry = [h for h in entry if h in enabled]
    if not entry and enabled:
        entry = [enabled[0]]

    device = dict(data.get("device") or {})
    device["profile"] = profile.id
    device["planned_headspaces"] = list(profile.planned_headspaces or profile.enabled_headspaces)
    data["device"] = device
    data["enabled_headspaces"] = enabled
    data["entry_headspaces"] = entry

    # Explicit headspaces block in config.yaml (used + sync policy)
    hs_block = dict(data.get("headspaces") or {})
    hs_block["enabled"] = list(enabled)
    hs_block["entry"] = list(entry)
    hs_block["planned"] = list(device.get("planned_headspaces") or [])
    # which organs participate in multi-device sync (subset of enabled)
    default_syncable = [h for h in enabled if h in ("markdown", "hearth", "teacher", "corespace")]
    hs_block["sync"] = list(hs_block.get("sync") or default_syncable)
    hs_block["filespace_root"] = "~/.ami/data"  # documentation key; runtime uses Config.headspace_data_dir
    data["headspaces"] = hs_block

    # audio defaults (USB mic/spk filled by ami config audio)
    if not isinstance(data.get("audio"), dict):
        from ami.day0.audio_setup import DEFAULT_AUDIO

        data["audio"] = dict(DEFAULT_AUDIO)

    if set_models:
        from ami.day0.provider_setup import apply_llm_provider, apply_stt

        apply_llm_provider(data, backend=profile.llm_backend, model=profile.llm_model)
        apply_stt(data, backend=profile.stt_backend, model=profile.stt_model)

    if set_sync_default:
        sync = dict(data.get("sync") or {})
        if not sync.get("provider"):
            apply_sync_provider(
                data,
                provider=profile.default_sync_provider,
                endpoint=sync.get("endpoint"),
            )
        else:
            # keep existing provider; still ensure shape
            apply_sync_provider(
                data,
                provider=str(sync.get("provider") or "none"),
                endpoint=sync.get("endpoint"),
                token_env=sync.get("token_env"),
                scope=sync.get("scope"),
            )

    # routing defaults for standard devices
    routing = dict(data.get("routing") or {})
    routing.setdefault("entry", "system1")
    routing.setdefault("speak", "auto")
    routing.setdefault("max_delegate_depth", 4)
    routing.setdefault("max_steps", 24)
    s1 = dict(routing.get("system1") or {})
    s1.setdefault("mode", "rules")
    s1.setdefault("confidence_direct", 0.75)
    s1.setdefault("confidence_enter", 0.45)
    routing["system1"] = s1
    data["routing"] = routing
    return data


def apply_sync_provider(
    data: Dict[str, Any],
    *,
    provider: str,
    endpoint: Optional[str] = None,
    token_env: Optional[str] = None,
    scope: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Process B: configure household headspace sync provider."""
    prov = (provider or "none").strip().lower()
    if prov not in SYNC_PROVIDERS:
        raise ValueError(f"unsupported sync provider '{provider}' (want: {', '.join(SYNC_PROVIDERS)})")

    sync: Dict[str, Any] = dict(data.get("sync") or {})
    sync["provider"] = prov
    sync["token_env"] = (token_env or sync.get("token_env") or DEFAULT_SYNC_TOKEN_ENV).strip()
    if scope is not None:
        sync["scope"] = [str(x).strip() for x in scope if str(x).strip()]
    else:
        sync.setdefault("scope", list(DEFAULT_SYNC_SCOPE))

    ep = (endpoint or "").strip() if endpoint is not None else (sync.get("endpoint") or "")
    if isinstance(ep, str):
        ep = ep.strip()
    else:
        ep = ""

    if prov == "none":
        sync["endpoint"] = ""
    elif prov in ("lan", "cloud"):
        if endpoint is not None:
            sync["endpoint"] = ep
        elif not sync.get("endpoint"):
            # lan default placeholder; cloud requires explicit URL on setup
            sync["endpoint"] = "http://127.0.0.1:4179/v1" if prov == "lan" else ""
        if prov == "cloud" and not str(sync.get("endpoint") or "").strip():
            raise ValueError("sync provider 'cloud' requires --url (sync.endpoint)")
    data["sync"] = sync
    return data


def validate_sync_config(data: Mapping[str, Any]) -> List[str]:
    """Return human warnings/errors (empty = ok shape)."""
    errs: List[str] = []
    sync = data.get("sync") or {}
    if not isinstance(sync, dict):
        return ["sync block must be a mapping"]
    prov = str(sync.get("provider") or "none").lower()
    if prov not in SYNC_PROVIDERS:
        errs.append(f"sync.provider invalid: {prov}")
        return errs
    if prov in ("lan", "cloud"):
        ep = str(sync.get("endpoint") or "").strip()
        if not ep:
            errs.append(f"sync.provider={prov} needs sync.endpoint URL")
        elif not (ep.startswith("http://") or ep.startswith("https://")):
            errs.append("sync.endpoint must be http(s) URL")
    scope = sync.get("scope")
    if scope is not None and not isinstance(scope, list):
        errs.append("sync.scope must be a list")
    return errs


def validate_device_headspaces(
    data: Mapping[str, Any],
    *,
    discoverable: Optional[Sequence[str]] = None,
) -> List[str]:
    """Warnings: entry subset, empty enable, unknown vs discoverable set."""
    from ami.ai.routing.system1 import validate_entry_subset

    errs: List[str] = []
    enabled_raw = data.get("enabled_headspaces") or []
    entry_raw = data.get("entry_headspaces") or []
    enabled = [str(x).strip() for x in enabled_raw if str(x).strip()] if isinstance(enabled_raw, list) else []
    entry = [str(x).strip() for x in entry_raw if str(x).strip()] if isinstance(entry_raw, list) else []
    if not enabled:
        errs.append("enabled_headspaces is empty — run: ami setup device --profile glass")
    errs.extend(validate_entry_subset(enabled, entry if entry else ["corespace"]))
    if discoverable is not None:
        known = {str(x).strip() for x in discoverable}
        for name in enabled:
            if name not in known:
                errs.append(
                    f"enabled headspace '{name}' not discoverable on this install "
                    f"(ok for portable keep/pocket/kids profiles until organ ships)"
                )
    return errs


def ensure_headspace_data_dirs(ami_home, enabled: Sequence[str]) -> List[str]:
    """Create ~/.ami/data/<hs>/ for each enabled organ (skills land later)."""
    from pathlib import Path

    root = Path(ami_home) / "data"
    root.mkdir(parents=True, exist_ok=True)
    created: List[str] = []
    for name in enabled:
        key = str(name).strip()
        if not key or key in ("old",):
            continue
        path = root / key
        if not path.is_dir():
            path.mkdir(parents=True, exist_ok=True)
            created.append(key)
        else:
            path.mkdir(parents=True, exist_ok=True)
    return created


@dataclass
class DeviceSetupSummary:
    profile: str
    enabled_headspaces: List[str] = field(default_factory=list)
    entry_headspaces: List[str] = field(default_factory=list)
    planned_headspaces: List[str] = field(default_factory=list)
    llm_backend: str = ""
    llm_model: str = ""
    stt_model: str = ""
    sync_provider: str = "none"
    sync_endpoint: str = ""
    data_dirs_created: List[str] = field(default_factory=list)
