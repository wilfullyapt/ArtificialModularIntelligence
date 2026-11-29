"""delegate_headspace_task + System-1 integration (no live LLM)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from ami.ai.routing.system1 import (
    HeadspaceRouteCatalog,
    RouteDecision,
    System1Router,
    build_catalog_from_maps,
)
from ami.core.interaction import InteractionStore, SpanKind
from ami.headspace.headspace import Headspace, ami_tool, collect_tool_methods
from ami.headspace.headspace_instructions import HeadspaceInstruction
from ami.headspace.hub import DelegationHub


class _Worker(Headspace):
    @ami_tool
    def ping(self, msg: str) -> str:
        """Echo a message."""
        return f"pong:{msg}"

    @ami_tool
    def add_to_list(self, list_name: str, item: str, index: int = -1) -> str:
        """Add item to named list."""
        return f"added:{list_name}:{item}"

    def query(self, prompt: str) -> HeadspaceInstruction:
        return HeadspaceInstruction(
            instructions=[],
            observation=f"WORKER_AGENT:{prompt[:40]}",
            name="markdown",
            steps=[{"action": {"action": "TASK COMPLETE"}, "thought": "q", "observation": f"did:{prompt[:40]}"}],
        )


class _Entry(Headspace):
    @ami_tool
    def local_only(self, x: str) -> str:
        """Local tool."""
        return f"local:{x}"

    def query(self, prompt: str) -> HeadspaceInstruction:
        return HeadspaceInstruction(
            instructions=[],
            observation="entry-done",
            name="corespace",
            steps=[{"observation": "entry-done"}],
        )


class _FakeBrain:
    """Minimal brain surface for delegate_headspace_task."""

    def __init__(self, catalog: List[HeadspaceRouteCatalog]):
        self._catalog = catalog
        self.router = System1Router(confidence_direct=0.75)
        self.last_route: Optional[RouteDecision] = None

    def route_system1(
        self,
        prompt: str,
        *,
        moment: str = "entry",
        hint: Optional[str] = None,
        from_headspace: Optional[str] = None,
        allow_self: bool = False,
    ) -> RouteDecision:
        d = self.router.route(
            prompt,
            self._catalog,
            moment=moment,
            hint=hint,
            from_headspace=from_headspace,
            allow_self=allow_self,
            allow_non_entry_tool=True,
        )
        self.last_route = d
        return d


def _catalog() -> List[HeadspaceRouteCatalog]:
    return build_catalog_from_maps(
        enabled=["corespace", "markdown"],
        entry=["corespace"],
        examples_by_hs={"markdown": ["Add an item to my list"]},
        skills_by_hs={
            "markdown": [
                {
                    "id": "grocery",
                    "triggers": ["grocery", "groceries", "shopping"],
                    "tools": ["add_to_list"],
                }
            ]
        },
        tools_by_hs={"markdown": ["add_to_list", "ping"], "corespace": ["local_only"]},
    )


def test_delegate_headspace_task_is_ami_tool():
    entry = _Entry.__new__(_Entry)
    names = {m.__name__ for m in collect_tool_methods(entry)}
    assert "delegate_headspace_task" in names


def test_delegate_headspace_task_via_system1_tool(tmp_path: Path):
    hub = DelegationHub(max_depth=3)
    turn = InteractionStore(root=tmp_path).start_turn(
        session_id="t", human_text="x", entry_headspace="corespace"
    )
    hub.bind_turn(turn)

    worker = _Worker.__new__(_Worker)
    _Worker._hs_name = "markdown"
    entry = _Entry.__new__(_Entry)
    _Entry._hs_name = "corespace"
    hub.register("markdown", worker)
    hub.register("corespace", entry)
    entry.bind_hub(hub)
    entry.bind_brain(_FakeBrain(_catalog()))

    out = entry.delegate_headspace_task("add milk to the grocery list", hint="markdown")
    assert "added:Groceries:milk" in out or "milk" in out.lower()
    assert "s1:markdown" in out or "tool" in out
    assert any(s.kind == SpanKind.TOOL for s in turn.spans)


def test_delegate_fallback_without_brain(tmp_path: Path):
    hub = DelegationHub(max_depth=3)
    worker = _Worker.__new__(_Worker)
    _Worker._hs_name = "markdown"
    entry = _Entry.__new__(_Entry)
    _Entry._hs_name = "corespace"
    hub.register("markdown", worker)
    hub.register("corespace", entry)
    entry.bind_hub(hub)
    # no brain → hint as target do-path
    out = entry.delegate_headspace_task("fold laundry", hint="markdown", mode="do")
    assert "WORKER_AGENT" in out or "did:" in out or "do→" in out
