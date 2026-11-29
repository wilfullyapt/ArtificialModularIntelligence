"""System-1 pure router + entry/tool policy locks."""

from __future__ import annotations

from ami.ai.routing.system1 import (
    HeadspaceRouteCatalog,
    System1Router,
    build_catalog_from_maps,
    extract_add_to_list_args,
    task_hash,
    validate_entry_subset,
)


def _catalog() -> list[HeadspaceRouteCatalog]:
    return build_catalog_from_maps(
        enabled=["corespace", "markdown", "neighbors"],
        entry=["corespace"],
        examples_by_hs={
            "corespace": ["Set a timer for 5 minutes", "What's today's date?"],
            "markdown": ["Add an item to my list", "Let me edit a markdown file"],
            "neighbors": ["Who is on the mesh?"],
        },
        skills_by_hs={
            "markdown": [
                {
                    "id": "grocery-list-house",
                    "triggers": ["grocery", "groceries", "shopping list", "shopping"],
                    "tools": ["add_to_list", "list_lists", "remove_from_list"],
                }
            ],
            "corespace": [
                {
                    "id": "corespace-routing",
                    "triggers": ["help", "what can you"],
                    "tools": ["delegate_headspace_task"],
                }
            ],
            "neighbors": [
                {
                    "id": "neighbors-presence",
                    "triggers": ["who is home", "neighbors", "mesh"],
                    "tools": ["list_peers", "status"],
                }
            ],
        },
        tools_by_hs={
            "markdown": ["add_to_list", "list_lists", "remove_from_list"],
            "corespace": ["set_timer"],
            "neighbors": ["list_peers", "status"],
        },
    )


def test_task_hash_stable():
    assert task_hash("Add milk") == task_hash("  add   milk ")
    assert task_hash("a") != task_hash("b")


def test_extract_add_to_list_args():
    args = extract_add_to_list_args("add milk to the grocery list")
    assert args is not None
    assert args["item"].lower() == "milk"
    assert args["list_name"] == "Groceries"


def test_high_conf_grocery_tool_even_if_not_entry():
    """Wil lock 1B: high-conf tool short-circuit outside entry set."""
    router = System1Router(confidence_direct=0.75)
    d = router.route(
        "add milk to the grocery list",
        _catalog(),
        moment="entry",
        allow_non_entry_tool=True,
    )
    assert d.primary is not None
    assert d.action == "tool"
    assert d.headspace == "markdown"
    assert d.tool == "add_to_list"
    assert d.args.get("item", "").lower() == "milk"
    assert d.confidence >= 0.75
    assert "s1:markdown/tool:add_to_list" == d.as_route_tag()


def test_non_high_conf_stays_in_entry_set():
    """Wil lock 1A: non high-conf human turns stay on entry_headspaces."""
    router = System1Router(confidence_direct=0.75, confidence_enter=0.45)
    # weak/ambiguous — neighbors triggers but not a fillable tool
    d = router.route(
        "tell me something about the mesh please",
        _catalog(),
        moment="entry",
    )
    assert d.primary is not None
    # markdown/neighbors not in entry → remapped to corespace entry
    assert d.headspace == "corespace"
    assert d.action == "entry"


def test_l0_help_scripted():
    router = System1Router()
    d = router.route("help", _catalog(), moment="entry")
    assert d.strategy == "l0"
    assert d.headspace == "corespace"
    assert d.action == "entry"


def test_delegate_moment_maps_entry_to_do():
    router = System1Router()
    d = router.route(
        "add eggs to shopping list",
        _catalog(),
        moment="delegate",
        from_headspace="corespace",
    )
    assert d.primary is not None
    # grocery should still prefer tool
    assert d.action in ("tool", "do")
    if d.action == "tool":
        assert d.tool == "add_to_list"


def test_validate_entry_subset():
    assert validate_entry_subset(["corespace", "markdown"], ["corespace"]) == []
    errs = validate_entry_subset(["corespace"], ["markdown"])
    assert errs and "markdown" in errs[0]


def test_system1_is_pure_no_mutation():
    """Router must not require hub/brain; decision only."""
    cat = _catalog()
    before = [c.name for c in cat]
    router = System1Router()
    d1 = router.route("add milk to groceries", cat, moment="entry")
    d2 = router.route("add milk to groceries", cat, moment="entry")
    assert d1.as_route_tag() == d2.as_route_tag()
    assert [c.name for c in cat] == before
