"""Keeper — read-mostly system knower (Hermes+Lamassu rhyme; no cluster mutate)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ami.core import Config
from ami.headspace import Headspace, ami_tool


class KeeperHeadspace(Headspace):
    """Explain device health, enabled mesh, releases — never mutate Stronghold."""

    @ami_tool
    def doctor_summary(self) -> str:
        """Summarize AMI readiness: config path, profile, enabled headspaces, llm backend."""
        cfg = Config()
        data = cfg.dict or {}
        device = data.get("device") or {}
        llm = data.get("llm") or {}
        enabled = data.get("enabled_headspaces") or []
        lines = [
            f"config={cfg.ami_config_filepath}",
            f"profile={device.get('profile', '(unset)')}",
            f"enabled={', '.join(str(x) for x in enabled)}",
            f"llm={llm.get('backend')}/{llm.get('model')}",
            f"data_dir={cfg.headspace_data_dir}",
        ]
        return " | ".join(lines)

    @ami_tool
    def list_enabled_headspaces(self) -> str:
        """List enabled headspaces and whether their filespace exists."""
        cfg = Config()
        enabled = cfg.dict.get("enabled_headspaces") or []
        root = cfg.headspace_data_dir
        rows: List[str] = []
        for name in enabled:
            p = root / str(name)
            rows.append(f"{name}: filespace={'ok' if p.is_dir() else 'MISSING'} path={p}")
        return "\n".join(rows) if rows else "(none enabled)"

    @ami_tool
    def release_status(self) -> str:
        """Show CURRENT/PREVIOUS release pointers under ~/.ami/releases."""
        cfg = Config()
        rel = cfg.releases_dir
        cur = rel / "CURRENT"
        prev = rel / "PREVIOUS"
        return (
            f"releases_dir={rel}\n"
            f"CURRENT={'yes ' + str(cur.resolve()) if cur.exists() else 'none'}\n"
            f"PREVIOUS={'yes ' + str(prev.resolve()) if prev.exists() else 'none'}"
        )

    @ami_tool
    def explain_capabilities(self) -> str:
        """Plain-language what this glass can do given enabled headspaces."""
        cfg = Config()
        enabled = [str(x) for x in (cfg.dict.get("enabled_headspaces") or [])]
        blurbs = {
            "corespace": "time, timers, reminders, default adult door",
            "markdown": "lists, notes, QR",
            "neighbors": "discover AMI peers on LAN / directory",
            "keeper": "system status and explain (this organ)",
            "hearth": "family coordination surface",
            "teacher": "child lessons / entry when identity present",
            "media": "media intents",
            "company": "founder goals board",
        }
        lines = [f"- {n}: {blurbs.get(n, 'custom/plugin organ')}" for n in enabled]
        return "This glass has:\n" + ("\n".join(lines) if lines else "(no organs enabled)")

    @ami_tool
    def write_keeper_note(self, note: str) -> str:
        """Append an operator note into keeper filespace (local only)."""
        path: Path = self.filespace / "operator_notes.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(note.strip() + "\n")
        return f"noted → {path}"
