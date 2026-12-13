"""Hearth — family coordination (chores, shared notes). No bank passwords."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from ami.headspace import Headspace, ami_tool


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class HearthHeadspace(Headspace):
    """Household coordination board stored under hearth filespace."""

    def _board_path(self) -> Path:
        p = self.filespace / "board.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.is_file():
            p.write_text(json.dumps({"items": []}, indent=2), encoding="utf-8")
        return p

    def _load(self) -> Dict[str, Any]:
        return json.loads(self._board_path().read_text(encoding="utf-8"))

    def _save(self, data: Dict[str, Any]) -> None:
        self._board_path().write_text(json.dumps(data, indent=2), encoding="utf-8")

    @ami_tool
    def list_board(self, status: str = "open") -> str:
        """List family board items. status: open|done|all."""
        data = self._load()
        items = data.get("items") or []
        want = (status or "open").strip().lower()
        rows: List[str] = []
        for i, it in enumerate(items):
            st = str(it.get("status") or "open")
            if want != "all" and st != want:
                continue
            owner = it.get("owner") or "unassigned"
            rows.append(f"[{i}] ({st}) {it.get('text')} — {owner}")
        return "\n".join(rows) if rows else f"(no {want} items)"

    @ami_tool
    def add_item(self, text: str, owner: str = "") -> str:
        """Add a chore/coordination item to the family board."""
        data = self._load()
        items = list(data.get("items") or [])
        items.append(
            {
                "text": text.strip(),
                "owner": (owner or "").strip(),
                "status": "open",
                "created_at": _utc_now(),
            }
        )
        data["items"] = items
        self._save(data)
        return f"added [{len(items)-1}] {text.strip()}"

    @ami_tool
    def complete_item(self, index: int) -> str:
        """Mark a board item done by index from list_board."""
        data = self._load()
        items = list(data.get("items") or [])
        if index < 0 or index >= len(items):
            return f"invalid index {index}"
        items[index]["status"] = "done"
        items[index]["done_at"] = _utc_now()
        data["items"] = items
        self._save(data)
        return f"done [{index}] {items[index].get('text')}"

    @ami_tool
    def household_note(self, note: str) -> str:
        """Append a freeform household note (not money secrets)."""
        path = self.filespace / "household_notes.md"
        with path.open("a", encoding="utf-8") as f:
            f.write(f"- {_utc_now()} {note.strip()}\n")
        return f"noted → {path}"
