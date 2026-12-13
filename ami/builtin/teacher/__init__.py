"""Teacher headspace — child entry + lessons (Vox claim consumer later)."""

from __future__ import annotations

from typing import Any

EXAMPLES = [
    "Start a lesson",
    "Quiz me on multiplication",
    "What are we learning today?",
    "Show lesson progress for this child",
    "Give a short reading exercise",
]

__version__ = "0.1.0"


def __getattr__(name: str) -> Any:
    if name == "Headspace":
        from .headspace import TeacherHeadspace as Headspace

        return Headspace
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["Headspace", "EXAMPLES"]
