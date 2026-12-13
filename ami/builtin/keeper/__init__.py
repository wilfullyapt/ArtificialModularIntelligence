"""Keeper headspace — system knower (doctor/releases/mesh explain). Read-mostly."""

from __future__ import annotations

from typing import Any

EXAMPLES = [
    "How is AMI doing?",
    "Run a doctor check",
    "What headspaces are enabled?",
    "What is the current release?",
    "Explain the mesh / neighbors status",
    "What can this glass do?",
]

__version__ = "0.1.0"


def __getattr__(name: str) -> Any:
    if name == "Headspace":
        from .headspace import KeeperHeadspace as Headspace

        return Headspace
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["Headspace", "EXAMPLES"]
