"""AMI home + config path resolution (no sudo).

SoR (Wil lock, install-config-align):
  ~/.ami/config.yaml          preferred live device config
  ~/.ami/ami_config.yaml      legacy; still read; migrated on write
  ~/.ami/.env                 secrets only
  ~/.ami/data/<headspace>/    headspace filespace (skills, state)
  $AMI_HOME                   optional override of ~/.ami
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional, Tuple

CONFIG_NAME = "config.yaml"
LEGACY_CONFIG_NAME = "ami_config.yaml"
TEMPLATE_CANDIDATES = ("config.yaml", "config_template.yaml")


def ami_home(override: Optional[Path | str] = None) -> Path:
    if override is not None and str(override).strip():
        return Path(override).expanduser()
    env = os.environ.get("AMI_HOME", "").strip()
    if env:
        return Path(env).expanduser()
    return Path.home() / ".ami"


def resolve_config_path(home: Optional[Path | str] = None) -> Path:
    """
    Path that *should* be used for writes.

    Prefer existing config.yaml; else legacy ami_config.yaml if present;
    else config.yaml (to be created).
    """
    root = ami_home(home)
    preferred = root / CONFIG_NAME
    legacy = root / LEGACY_CONFIG_NAME
    if preferred.is_file():
        return preferred
    if legacy.is_file():
        return legacy
    return preferred


def config_path_for(home: Optional[Path | str] = None) -> Path:
    """Alias used by day0/cli — always the write target after resolve."""
    return resolve_config_path(home)


def migrate_legacy_config(home: Optional[Path | str] = None) -> Tuple[Path, bool]:
    """
    If only ami_config.yaml exists, copy to config.yaml (keep legacy file).
    Returns (active_path, did_migrate).
    """
    root = ami_home(home)
    preferred = root / CONFIG_NAME
    legacy = root / LEGACY_CONFIG_NAME
    if preferred.is_file():
        return preferred, False
    if legacy.is_file():
        shutil.copy2(legacy, preferred)
        return preferred, True
    return preferred, False


def find_repo_template(repo_root: Path) -> Path:
    for name in TEMPLATE_CANDIDATES:
        p = repo_root / name
        if p.is_file():
            return p
    raise FileNotFoundError(f"no config template under {repo_root} ({TEMPLATE_CANDIDATES})")


def env_path_for(home: Optional[Path | str] = None) -> Path:
    return ami_home(home) / ".env"


def headspace_data_root(home: Optional[Path | str] = None) -> Path:
    """~/.ami/data — one subdirectory per enabled headspace id."""
    return ami_home(home) / "data"


def headspace_data_dir(name: str, home: Optional[Path | str] = None) -> Path:
    return headspace_data_root(home) / str(name).strip()
