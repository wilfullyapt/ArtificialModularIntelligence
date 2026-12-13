"""Hearth headspace — family coordination surface (Agathos rhyme; no bank secrets)."""

from __future__ import annotations

from typing import Any

EXAMPLES = [
    "What's on the family board?",
    "Add a chore to take out trash",
    "List open family tasks",
    "Who owns dinner this week?",
    "Add a household note for the weekend",
]

__version__ = "0.1.0"


def __getattr__(name: str) -> Any:
    if name == "Headspace":
        from .headspace import HearthHeadspace as Headspace

        return Headspace
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["Headspace", "EXAMPLES"]
