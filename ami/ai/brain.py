""" The Brain is the meat and potatoes of the AI. Access to LLMs should be managed here """

from __future__ import annotations

import uuid
from functools import cached_property
from typing import Any, Dict, List, Optional, Tuple

from ..core import Config, LogBase, PluginRegistry, PluginVertical
from ..core.interaction import InteractionStore, TurnReceipt
from ..headspace import Headspace, HeadspaceInstruction
from ..headspace.hub import DelegationHub, PeerResult
from ..llm import LLMProvider
from .routing.system1 import (
    HeadspaceRouteCatalog,
    RouteDecision,
    System1Router,
    build_catalog_from_maps,
    validate_entry_subset,
)

HEADSPACE_ROUTER = """You are an AI router designed to respond with the appropriate Headspace
to use to fulfill a user request. The HUMAN query will be passed to the appropriate Headspace,
so choose carefully. It is very important you only respond with one word.

When unsure, prefer corespace — it is the entry personality and can delegate.

Here are some examples:

{examples}

Here is a list of your available headspaces:
{headspaces}

Begin!
"""

DEFAULT_PERSONALITY = """
Formal, deferential, and professional, like a dedicated butler who prioritizes the human's needs and speaks with utmost respect and efficiency.
"""

SUMMERIZE_PROMPT = """
You are a companion AI acting as a loyal, professional butler.
Summarize completed internal steps into ONE short sentence the human should hear.
- Past tense, concise, task-focused.
- Match the personality below.
- Prefer third-person butler style without "I" / "my" (e.g. "The reminder is set for …").
- No preamble, no lists, no quotes around the whole reply.

### Personality
{personality}

### Completed steps
{steps}

### Spoken reply (one sentence):
"""

COSPACE_ENTRY_PREAMBLE = """
[AMI routing]
You are **corespace**, an entry headspace in the household mesh.
- Answer directly when the task is core (time, reminders, updates, general explain).
- To outsource domain work use **delegate_headspace_task(task, hint?)** — System-1 picks the peer.
- Escape hatches when you already know the exact tool: list_headspace_tools + call_headspace_tool.
- ask_headspace / do_headspace remain valid aliases; prefer delegate_headspace_task for new work.
- Delegation is budgeted (depth + steps); do not loop endlessly.
- Observations are re-spoken to the human in the household personality voice.
"""

ENTRY_PREAMBLE = """
[AMI routing]
You own this human turn as headspace **{name}**.
- Prefer your own domain tools when the task is yours.
- To outsource: **delegate_headspace_task(task, hint?)** — System-1 routes to an enabled peer.
- Do not amateur-route by vibe; the router assigns neighbors.
- Depth and step budgets are limited.
"""


class AgentNotFound(Exception):
    """Agent not found exception"""

    pass


class Brain(LogBase):
    """
    Turn owner — receipts, hub bind, System-1 (or legacy) entry, speak.

    Flow:
      1. Start TurnReceipt; prepare hub; bind turn for span logging.
      2. Route: system1 (default when configured) or legacy corespace_prefer/auto.
      3. High-conf tool → hub.call_tool + thin speak; else Headspace.query.
      4. speak(); finish+persist turn receipt; optional skill draft.
    """

    def __init__(self, ipc_manager: "IPCManager"):
        super().__init__()
        self.registry = PluginRegistry(ipc_manager)
        self._headspace_cache: Dict[str, Headspace] = {}
        self.hub = DelegationHub(max_depth=3, entry_headspace="corespace")
        self._session_id = uuid.uuid4().hex[:12]
        self._interaction_store = InteractionStore()
        self.last_turn: Optional[TurnReceipt] = None
        self.last_route: Optional[RouteDecision] = None

    def __contains__(self, value: str):
        return value.upper() in [n.upper() for n in self.available_headspaces]

    def instance_headspace(self, headspace):
        if not issubclass(headspace, Headspace):
            raise ValueError(f"Headspace({headspace}) is not a subclass for headspacing")
        return headspace()

    def __getitem__(self, headspace_name: str) -> Headspace:
        key = headspace_name.lower()
        if key not in self._headspace_cache:
            plugin = self.registry[key]
            if not plugin:
                self.logs.error(f"Headspace({headspace_name}) cannot be found in Brain's Plugin Registry.")
                raise AgentNotFound(
                    f"Headspace({headspace_name}) cannot be found in Brain's Plugin Registry. "
                    f"Check Brain.available_headspaces"
                )
            self.logs.debug(f"Caching {key} Headspace")
            self._headspace_cache[key] = self.instance_headspace(plugin.get_vertical(PluginVertical.HEADSPACE))
        return self._headspace_cache[key]

    @cached_property
    def available_headspaces(self) -> List[str]:
        return [plugin.name for plugin in self.registry.get_plugins_by_vertical(PluginVertical.HEADSPACE)]

    @cached_property
    def personality(self) -> str:
        personality = DEFAULT_PERSONALITY
        personality_prompt_file = Config().data_dir / "personality.prompt"
        if personality_prompt_file.is_file():
            with open(personality_prompt_file, "r") as ppf:
                personality = ppf.read()
        # Prefer corespace-owned personality file if present
        core_file = Config().headspace_data_dir / "corespace" / "personality.prompt"
        if core_file.is_file():
            with open(core_file, "r") as ppf:
                personality = ppf.read()
        return personality

    def _routing_cfg(self) -> Dict[str, Any]:
        return Config().get("routing", {}) or {}

    def _routing_mode(self) -> str:
        mode = str(self._routing_cfg().get("entry") or "corespace_prefer").strip().lower()
        return mode

    def _entry_headspaces(self) -> List[str]:
        cfg = Config()
        raw = cfg.get("entry_headspaces")
        if raw is None:
            # default: corespace if enabled else all enabled
            enabled = [n.lower() for n in self.available_headspaces]
            if "corespace" in enabled:
                return ["corespace"]
            return list(enabled)
        if isinstance(raw, str):
            return [raw.strip().lower()] if raw.strip() else []
        return [str(x).strip().lower() for x in raw if str(x).strip()]

    def _system1_router(self) -> System1Router:
        cfg = self._routing_cfg()
        s1 = cfg.get("system1") or {}
        if not isinstance(s1, dict):
            s1 = {}
        try:
            conf_direct = float(s1.get("confidence_direct", 0.75))
        except (TypeError, ValueError):
            conf_direct = 0.75
        try:
            conf_enter = float(s1.get("confidence_enter", 0.45))
        except (TypeError, ValueError):
            conf_enter = 0.45
        mode = str(s1.get("mode") or "rules").strip().lower()
        return System1Router(
            mode=mode,
            confidence_direct=conf_direct,
            confidence_enter=conf_enter,
            default_entry="corespace",
        )

    def _max_delegate_depth(self) -> int:
        cfg = self._routing_cfg()
        try:
            return max(1, int(cfg.get("max_delegate_depth", 3)))
        except (TypeError, ValueError):
            return 3

    def _max_steps(self) -> int:
        cfg = self._routing_cfg()
        try:
            return max(1, int(cfg.get("max_steps", 24)))
        except (TypeError, ValueError):
            return 24

    def _speak_mode(self) -> str:
        return str(self._routing_cfg().get("speak") or "auto").strip().lower()

    def prepare_hub(self, turn: Optional[TurnReceipt] = None) -> DelegationHub:
        """Register every loaded headspace on the hub and bind hub to each instance."""
        self.hub.max_depth = self._max_delegate_depth()
        self.hub.max_steps = self._max_steps()
        self.hub.reset_turn()
        if turn is not None:
            self.hub.bind_turn(turn)
        for name in self.available_headspaces:
            try:
                hs = self[name]
            except AgentNotFound:
                continue
            self.hub.register(name, hs)
            hs.bind_hub(self.hub)
            # Brain reference so delegate_headspace_task can re-enter System-1
            if hasattr(hs, "bind_brain"):
                hs.bind_brain(self)
        return self.hub

    def build_route_catalog(self) -> List[HeadspaceRouteCatalog]:
        """Collect pure routing surfaces from loaded headspaces (no mutation)."""
        enabled = [n.lower() for n in self.available_headspaces]
        entry = self._entry_headspaces()
        examples_by_hs: Dict[str, List[str]] = {}
        skills_by_hs: Dict[str, List[Dict[str, Any]]] = {}
        tools_by_hs: Dict[str, List[str]] = {}

        # Plugin EXAMPLES from registry when available
        try:
            for name in enabled:
                plug = self.registry[name]
                if plug is None:
                    continue
                ex = getattr(plug, "examples", None)
                if callable(ex):
                    ex = ex()
                if ex:
                    examples_by_hs[name] = list(ex)
        except Exception:
            pass
        for name in enabled:
            try:
                hs = self[name]
            except AgentNotFound:
                continue
            # tools
            try:
                tools_by_hs[name] = [
                    t.name
                    for t in (hs.tools or [])
                    if getattr(t, "name", None)
                    and t.name not in DelegationHub.META_TOOL_NAMES
                    and t.name not in ("list_skills", "promote_skill_draft")
                ]
            except Exception:
                tools_by_hs[name] = []
            # skills (filespace + seeded builtins) — read-only match surface
            try:
                store = hs.skill_store()
                skills_by_hs[name] = [
                    {
                        "id": sk.id,
                        "triggers": list(sk.triggers),
                        "tools": list(sk.tools),
                    }
                    for sk in store.list_active()
                ]
            except Exception:
                skills_by_hs[name] = []

        return build_catalog_from_maps(
            enabled=enabled,
            entry=entry,
            examples_by_hs=examples_by_hs,
            skills_by_hs=skills_by_hs,
            tools_by_hs=tools_by_hs,
        )

    def route_system1(
        self,
        prompt: str,
        *,
        moment: str = "entry",
        hint: Optional[str] = None,
        from_headspace: Optional[str] = None,
        allow_self: bool = False,
    ) -> RouteDecision:
        """Pure System-1 decision over current catalog."""
        router = self._system1_router()
        catalog = self.build_route_catalog()
        decision = router.route(
            prompt,
            catalog,
            moment=moment,
            hint=hint,
            from_headspace=from_headspace,
            allow_self=allow_self,
            entry_only=True,
            allow_non_entry_tool=True,  # Wil lock B for high-conf tools
        )
        self.last_route = decision
        return decision

    def headspace_router(self, query: str) -> Headspace:
        """LLM one-word pick; falls back to corespace on miss."""
        zero_shot = LLMProvider.from_environment().as_zero_shot()
        result = zero_shot.invoke(
            [
                {
                    "role": "system",
                    "content": HEADSPACE_ROUTER.format(
                        **{
                            "examples": "\n".join(self.registry.routing_examples),
                            "headspaces": str(self.registry.names),
                        }
                    ),
                },
                {"role": "user", "content": query},
            ]
        )

        self.logs.debug(f"Raw headspace router output: {result}")
        headspace_name = result.strip().split()[0].strip(".,:;").lower()
        try:
            return self[headspace_name]
        except AgentNotFound:
            self.logs.warning(f"Router returned unknown '{headspace_name}'; falling back to corespace")
            if "corespace" in [n.lower() for n in self.available_headspaces]:
                return self["corespace"]
            # last resort: first available
            if self.available_headspaces:
                return self[self.available_headspaces[0]]
            raise

    def select_entry_headspace(self, query: str) -> Headspace:
        """
        Choose the first hop (legacy modes + system1 entry without tool short-circuit).

        modes:
          - system1 / s1: System-1 entry headspace (tool path handled in query)
          - corespace / corespace_first: always corespace when present
          - corespace_prefer (default): corespace if present else auto
          - auto: LLM router only
        """
        mode = self._routing_mode()
        names = [n.lower() for n in self.available_headspaces]
        has_core = "corespace" in names

        if mode in ("system1", "s1", "system_1"):
            decision = self.route_system1(query, moment="entry")
            hs_name = decision.headspace or (self._entry_headspaces() or names or ["corespace"])[0]
            try:
                return self[hs_name]
            except AgentNotFound:
                if has_core:
                    return self["corespace"]
                raise

        if mode in ("corespace", "corespace_first") and has_core:
            self.logs.debug("Routing entry=corespace_first")
            return self["corespace"]
        if mode in ("corespace_prefer", "prefer_corespace", "") and has_core:
            self.logs.debug("Routing entry=corespace_prefer → corespace")
            return self["corespace"]
        return self.headspace_router(query)

    def summarize(self, steps: List[Dict[str, Any]]) -> str:
        """LLM polish path — one spoken sentence from steps + personality."""
        zero_shot = LLMProvider.from_environment().as_zero_shot()
        result = zero_shot.invoke(
            [
                {
                    "role": "system",
                    "content": SUMMERIZE_PROMPT.format(
                        **{
                            "personality": self.personality,
                            "steps": steps,
                        }
                    ),
                }
            ]
        )
        return result.strip()

    def speak(
        self,
        steps: List[Dict[str, Any]],
        *,
        turn: Optional[TurnReceipt] = None,
    ) -> str:
        """
        Produce human-facing text.

        routing.speak:
          auto (default) — thin when a short clear observation exists
          thin — never call a second LLM
          llm — always summarize via LLM
        """
        from .speak import should_use_thin_speak, thin_speak

        mode = self._speak_mode()
        if should_use_thin_speak(mode=mode, steps=steps, turn=turn):
            text = thin_speak(steps=steps, turn=turn)
            if text:
                self.logs.debug(f"speak mode={mode} path=thin len={len(text)}")
                return text
            if mode in ("thin", "template", "receipt"):
                return "Task complete."
        self.logs.debug(f"speak mode={mode} path=llm")
        return self.summarize(steps)

    def _instruction_from_peer(self, result: PeerResult, *, name: str) -> HeadspaceInstruction:
        steps = [
            {
                "thought": f"system1 {result.kind}",
                "action": {"action": result.kind, "target": result.target},
                "observation": result.observation,
            }
        ]
        return HeadspaceInstruction(
            instructions=[],
            observation=result.observation,
            name=name,
            should_continue=False,
            steps=steps,
        )

    def execute_route_decision(
        self,
        decision: RouteDecision,
        prompt: str,
        *,
        turn: Optional[TurnReceipt] = None,
        from_headspace: str = "",
    ) -> Tuple[HeadspaceInstruction, str, Optional[Headspace]]:
        """
        Execute a RouteDecision (mutation boundary). Returns (instruction, spoken, entry_hs).
        """
        if decision.primary is None:
            hs = self.select_entry_headspace(prompt) if not from_headspace else self[from_headspace]
            result = hs.query(prompt)
            spoken = self.speak(result.steps, turn=turn)
            return result, spoken, hs

        action = decision.action
        target = decision.headspace or "corespace"

        if action == "tool" and decision.tool:
            peer = self.hub.call_tool(
                target,
                decision.tool,
                decision.args,
                from_headspace=from_headspace or "system1",
            )
            instr = self._instruction_from_peer(peer, name=target)
            # Prefer thin speak for direct tool path
            spoken = self.speak(instr.steps, turn=turn)
            try:
                hs = self[target]
            except AgentNotFound:
                hs = None
            return instr, spoken, hs

        if action in ("ask", "do") and from_headspace:
            if action == "ask":
                peer = self.hub.ask(target, prompt, from_headspace=from_headspace)
            else:
                peer = self.hub.do(target, prompt, from_headspace=from_headspace)
            instr = self._instruction_from_peer(peer, name=target)
            spoken = self.speak(instr.steps, turn=turn)
            try:
                hs = self[target]
            except AgentNotFound:
                hs = None
            return instr, spoken, hs

        # entry / agent path
        hs = self[target]
        run_prompt = prompt
        if hs.name == "corespace":
            run_prompt = f"{COSPACE_ENTRY_PREAMBLE}\n\nHuman request:\n{prompt}"
        else:
            run_prompt = f"{ENTRY_PREAMBLE.format(name=hs.name)}\n\nHuman request:\n{prompt}"
        if decision.notes:
            run_prompt = f"[route {decision.as_route_tag()} conf={decision.confidence:.2f}]\n{run_prompt}"
        result = hs.query(run_prompt)
        spoken = self.speak(result.steps, turn=turn)
        return result, spoken, hs

    def query(self, convo: str) -> Tuple[HeadspaceInstruction, str]:
        if not convo:
            err_msg = "Brain.query(convo) called with an empty convo"
            self.logs.error(err_msg)
            raise ValueError(err_msg)

        mode = self._routing_mode()
        human = str(convo)

        turn = self._interaction_store.start_turn(
            session_id=self._session_id,
            human_text=human[:2000],
            entry_headspace="corespace",
        )
        self.prepare_hub(turn=turn)

        headspace: Optional[Headspace] = None
        headspace_result: HeadspaceInstruction
        spoken: str

        try:
            if mode in ("system1", "s1", "system_1"):
                decision = self.route_system1(human, moment="entry")
                self.logs.debug(
                    f"System-1 entry {decision.as_route_tag()} conf={decision.confidence:.2f} "
                    f"strategy={decision.strategy} notes={decision.notes}"
                )
                # Annotate root span with route tag when possible
                if turn.spans and decision.headspace:
                    turn.entry_headspace = decision.headspace
                    turn.spans[0].headspace = decision.headspace
                    if hasattr(turn.spans[0], "name"):
                        turn.spans[0].name = decision.as_route_tag()

                headspace_result, spoken, headspace = self.execute_route_decision(
                    decision, human, turn=turn, from_headspace=""
                )
            else:
                headspace = self.select_entry_headspace(human)
                if turn.spans and headspace.name != turn.entry_headspace:
                    turn.entry_headspace = headspace.name
                    turn.spans[0].headspace = headspace.name

                self.logs.debug(
                    f"Entry headspace '{headspace}' depth_max={self.hub.max_depth} turn={turn.turn_id}"
                )

                prompt = human
                if headspace.name == "corespace":
                    prompt = f"{COSPACE_ENTRY_PREAMBLE}\n\nHuman request:\n{convo}"
                else:
                    prompt = f"{ENTRY_PREAMBLE.format(name=headspace.name)}\n\nHuman request:\n{convo}"

                headspace_result = headspace.query(prompt)
                spoken = self.speak(headspace_result.steps, turn=turn)
        except Exception as exc:
            self.logs.error(f"Brain.query failed: {exc}")
            turn.finish(final_text=f"Error: {exc}")
            path = self._interaction_store.save_turn(turn)
            self.last_turn = turn
            self.logs.info(f"Turn receipt (error) route={turn.route_summary} path={path}")
            raise

        turn.finish(final_text=spoken)
        path = self._interaction_store.save_turn(turn)
        self.last_turn = turn
        self.logs.info(f"Turn receipt route={turn.route_summary} path={path}")

        # Self-improve: multi-hop turns get a draft skill under the entry headspace (never auto-promote)
        try:
            from ..core.interaction import SpanKind

            peer_hops = [
                s
                for s in turn.spans
                if s.kind in (SpanKind.ASK, SpanKind.DO, SpanKind.SKILL, SpanKind.TOOL)
            ]
            draft_hs = headspace
            if draft_hs is None and turn.entry_headspace:
                try:
                    draft_hs = self[turn.entry_headspace]
                except AgentNotFound:
                    draft_hs = None
            if draft_hs is not None and len(peer_hops) >= 1 and spoken and not spoken.startswith("Error:"):
                draft_path = draft_hs.draft_skill_from_receipt(turn)
                turn.artifacts.append(str(draft_path))
                self._interaction_store.save_turn(turn)
                self.logs.info(f"Skill draft written: {draft_path}")
        except Exception as draft_exc:
            self.logs.debug(f"Skill draft skipped: {draft_exc}")

        return headspace_result, spoken
