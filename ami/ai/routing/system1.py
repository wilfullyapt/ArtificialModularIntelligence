"""System-1 router — pure intent → RouteDecision (no side effects).

L0 scripted + L1 triggers/EXAMPLES only for v1. No model download.
Mutation happens only after Brain/Hub executes a decision.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def task_hash(text: str) -> str:
    """Stable short hash for cycle detection (normalized whitespace/case)."""
    norm = re.sub(r"\s+", " ", (text or "").strip().lower())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class RouteCandidate:
    headspace: str
    action: str  # tool | entry | ask | do
    tool: Optional[str] = None
    args: Dict[str, Any] = field(default_factory=dict)
    score: float = 0.0
    reason: str = ""


@dataclass(frozen=True)
class RouteDecision:
    """Pure routing result — never mutates world state."""

    primary: Optional[RouteCandidate]
    confidence: float
    strategy: str  # l0 | l1 | fallback | refuse
    notes: str = ""
    candidates: Tuple[RouteCandidate, ...] = ()
    task_hash: str = ""

    @property
    def action(self) -> str:
        return self.primary.action if self.primary else "fallback"

    @property
    def headspace(self) -> Optional[str]:
        return self.primary.headspace if self.primary else None

    @property
    def tool(self) -> Optional[str]:
        return self.primary.tool if self.primary else None

    @property
    def args(self) -> Dict[str, Any]:
        return dict(self.primary.args) if self.primary else {}

    def as_route_tag(self) -> str:
        if not self.primary:
            return f"s1:{self.strategy}"
        p = self.primary
        if p.action == "tool" and p.tool:
            return f"s1:{p.headspace}/tool:{p.tool}"
        return f"s1:{p.headspace}/{p.action}"


@dataclass
class HeadspaceRouteCatalog:
    """Static routing surface for one enabled headspace (pure data)."""

    name: str
    examples: List[str] = field(default_factory=list)
    # skills: list of {id, triggers, tools}
    skills: List[Dict[str, Any]] = field(default_factory=list)
    tool_names: List[str] = field(default_factory=list)
    is_entry: bool = False


# L0 exact / near-exact scripted intents (free).
_L0_SCRIPTS: List[Tuple[re.Pattern[str], RouteCandidate]] = [
    (
        re.compile(r"^\s*what can you do\??\s*$", re.I),
        RouteCandidate(
            headspace="corespace",
            action="entry",
            score=1.0,
            reason="l0:what-can-you-do",
        ),
    ),
    (
        re.compile(r"^\s*(help|help me)\s*$", re.I),
        RouteCandidate(
            headspace="corespace",
            action="entry",
            score=1.0,
            reason="l0:help",
        ),
    ),
]


def _token_overlap(a: str, b: str) -> float:
    ta = {t for t in re.findall(r"[a-z0-9]{2,}", a.lower()) if t}
    tb = {t for t in re.findall(r"[a-z0-9]{2,}", b.lower()) if t}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(max(len(ta), len(tb)))


def _best_example_score(prompt: str, examples: Sequence[str]) -> float:
    best = 0.0
    pl = (prompt or "").lower()
    for ex in examples:
        el = (ex or "").lower()
        if not el:
            continue
        if el in pl or pl in el:
            best = max(best, 0.85)
        best = max(best, _token_overlap(pl, el) * 0.7)
    return best


def _trigger_score(prompt: str, triggers: Sequence[str]) -> Tuple[float, str]:
    text = (prompt or "").lower()
    best = 0.0
    hit = ""
    for trig in triggers:
        t = (trig or "").strip().lower()
        if not t:
            continue
        if t in text:
            # longer triggers beat short noise
            score = min(1.0, 0.55 + 0.05 * len(t.split()))
            if len(t) >= 8:
                score = max(score, 0.75)
            if score > best:
                best = score
                hit = t
    return best, hit


def extract_add_to_list_args(prompt: str, *, default_list: str = "Groceries") -> Optional[Dict[str, Any]]:
    """
    Crude slot-fill for grocery/list adds — pure, best-effort.

    Examples:
      'add milk to the grocery list' → item=milk, list_name=Groceries
      'add eggs to shopping' → item=eggs
    """
    text = (prompt or "").strip()
    if not text:
        return None
    patterns = [
        r"(?i)\badd\s+(.+?)\s+to\s+(?:the\s+)?(?:my\s+)?(?:grocery|groceries|shopping)(?:\s+list)?\b",
        r"(?i)\badd\s+(.+?)\s+to\s+(?:the\s+)?(?:my\s+)?list\b",
        r"(?i)\b(?:put|buy)\s+(.+?)\s+on\s+(?:the\s+)?(?:grocery|groceries|shopping)(?:\s+list)?\b",
        r"(?i)\b(?:need|get)\s+(.+?)(?:\s+for\s+(?:the\s+)?(?:grocery|store))?\s*$",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if not m:
            continue
        item = m.group(1).strip(" .,!?;:\"'")
        # strip trailing list phrases if captured
        item = re.sub(
            r"(?i)\s+(to\s+)?(the\s+)?(grocery|groceries|shopping)(\s+list)?$",
            "",
            item,
        ).strip()
        if not item or len(item) > 80:
            continue
        # reject if still looks like whole sentence noise
        if item.lower() in ("it", "that", "this", "something"):
            continue
        return {"list_name": default_list, "item": item}
    return None


def _skill_tool_candidate(
    prompt: str,
    hs_name: str,
    skill: Dict[str, Any],
    tool_names: Sequence[str],
) -> Optional[RouteCandidate]:
    """If skill prefers tools and args can be filled, propose direct tool."""
    tools = [str(t) for t in (skill.get("tools") or []) if t]
    # Prefer domain tools that exist on the headspace
    domain = [t for t in tools if t in set(tool_names)]
    if not domain:
        domain = tools
    if not domain:
        return None

    # Prefer add_to_list when grocery-ish
    if "add_to_list" in domain:
        args = extract_add_to_list_args(prompt)
        if args:
            return RouteCandidate(
                headspace=hs_name,
                action="tool",
                tool="add_to_list",
                args=args,
                score=0.92,
                reason=f"l1:skill:{skill.get('id', '')}/add_to_list",
            )

    # Single no-arg-ish tool: list_lists etc. only when prompt is clearly a list request
    if len(domain) == 1 and domain[0] in ("list_lists", "list_peer_headspaces", "list_skills"):
        return RouteCandidate(
            headspace=hs_name,
            action="tool",
            tool=domain[0],
            args={},
            score=0.8,
            reason=f"l1:skill:{skill.get('id', '')}/{domain[0]}",
        )
    return None


def score_catalog(
    prompt: str,
    catalog: Sequence[HeadspaceRouteCatalog],
    *,
    hint: Optional[str] = None,
    from_headspace: Optional[str] = None,
    allow_self: bool = False,
) -> List[RouteCandidate]:
    """Score all catalog entries; pure."""
    out: List[RouteCandidate] = []
    hint_l = (hint or "").strip().lower()
    from_l = (from_headspace or "").strip().lower()

    for hs in catalog:
        name = hs.name.lower()
        if from_l and name == from_l and not allow_self:
            continue

        base = 0.0
        reasons: List[str] = []

        if hint_l and (hint_l == name or hint_l in name):
            base = max(base, 0.9)
            reasons.append("hint")

        ex_score = _best_example_score(prompt, hs.examples)
        if ex_score > base:
            base = ex_score
            reasons.append(f"examples:{ex_score:.2f}")

        best_skill_score = 0.0
        best_skill: Optional[Dict[str, Any]] = None
        for sk in hs.skills:
            sc, hit = _trigger_score(prompt, sk.get("triggers") or [])
            if sc > best_skill_score:
                best_skill_score = sc
                best_skill = sk
                reasons.append(f"trigger:{hit}")

        if best_skill_score > base:
            base = best_skill_score

        if base <= 0.0 and not (hint_l and hint_l == name):
            continue

        # Tool fast-path attempt
        tool_cand = None
        if best_skill is not None and best_skill_score >= 0.55:
            tool_cand = _skill_tool_candidate(prompt, name, best_skill, hs.tool_names)

        if tool_cand is not None:
            # blend skill score into tool candidate
            tool_cand = RouteCandidate(
                headspace=tool_cand.headspace,
                action=tool_cand.action,
                tool=tool_cand.tool,
                args=tool_cand.args,
                score=max(tool_cand.score, base),
                reason=";".join(reasons + [tool_cand.reason]),
            )
            out.append(tool_cand)
        else:
            out.append(
                RouteCandidate(
                    headspace=name,
                    action="entry",
                    score=base,
                    reason=";".join(reasons) or "l1",
                )
            )

    out.sort(key=lambda c: c.score, reverse=True)
    return out


@dataclass
class System1Router:
    """
    Pure System-1 router.

    mode:
      rules  — L0 + L1 only (default v1)
      hybrid — same as rules for now (L2 model reserved)
      model  — reserved; falls back to rules until L2 exists
    """

    mode: str = "rules"
    confidence_direct: float = 0.75
    confidence_enter: float = 0.45
    default_entry: str = "corespace"

    def route(
        self,
        prompt: str,
        catalog: Sequence[HeadspaceRouteCatalog],
        *,
        moment: str = "entry",  # entry | delegate
        hint: Optional[str] = None,
        from_headspace: Optional[str] = None,
        allow_self: bool = False,
        entry_only: bool = False,
        allow_non_entry_tool: bool = True,
    ) -> RouteDecision:
        """
        moment=entry: human turn front door.
        moment=delegate: mid-turn peer outsourcing.

        Locks (Wil):
          - High-conf tool may short-circuit even if hs ∉ entry (B).
          - Otherwise human entry stays within entry_headspaces (A).
        """
        th = task_hash(prompt)
        text = (prompt or "").strip()
        if not text:
            return RouteDecision(
                primary=None,
                confidence=0.0,
                strategy="fallback",
                notes="empty prompt",
                task_hash=th,
            )

        # L0 scripted
        for pat, cand in _L0_SCRIPTS:
            if pat.match(text):
                # only if headspace still in catalog
                names = {c.name.lower() for c in catalog}
                if cand.headspace.lower() in names:
                    # entry gate for non-tool L0
                    if moment == "entry" and entry_only:
                        entry_names = {c.name.lower() for c in catalog if c.is_entry}
                        if cand.headspace.lower() not in entry_names and entry_names:
                            # remap to default entry
                            remapped = RouteCandidate(
                                headspace=self._pick_default_entry(catalog),
                                action="entry",
                                score=cand.score,
                                reason=cand.reason + "+entry-remap",
                            )
                            return RouteDecision(
                                primary=remapped,
                                confidence=remapped.score,
                                strategy="l0",
                                notes="l0 remapped to entry set",
                                candidates=(remapped,),
                                task_hash=th,
                            )
                    return RouteDecision(
                        primary=cand,
                        confidence=cand.score,
                        strategy="l0",
                        notes=cand.reason,
                        candidates=(cand,),
                        task_hash=th,
                    )

        scored = score_catalog(
            text,
            catalog,
            hint=hint,
            from_headspace=from_headspace,
            allow_self=allow_self,
        )

        if not scored:
            fallback_hs = self._pick_default_entry(catalog) if moment == "entry" else None
            if fallback_hs:
                fb = RouteCandidate(
                    headspace=fallback_hs,
                    action="entry",
                    score=0.0,
                    reason="fallback-default-entry",
                )
                return RouteDecision(
                    primary=fb,
                    confidence=0.0,
                    strategy="fallback",
                    notes="no L1 match",
                    candidates=(fb,),
                    task_hash=th,
                )
            return RouteDecision(
                primary=None,
                confidence=0.0,
                strategy="fallback",
                notes="no match",
                task_hash=th,
            )

        primary = scored[0]

        # Apply entry vs tool policy (Wil lock 1: B high-conf tool, else A)
        if moment == "entry":
            entry_names = {c.name.lower() for c in catalog if c.is_entry}
            enabled = {c.name.lower() for c in catalog}
            if primary.action == "tool" and primary.score >= self.confidence_direct:
                # B: high-conf tool allowed even if not entry
                if primary.headspace not in enabled:
                    primary = self._as_entry(self._pick_default_entry(catalog), primary.score, "tool-hs-disabled")
                # else keep tool short-circuit (allow_non_entry_tool)
                elif not allow_non_entry_tool and primary.headspace not in entry_names:
                    primary = RouteCandidate(
                        headspace=primary.headspace
                        if primary.headspace in entry_names
                        else self._pick_default_entry(catalog),
                        action="entry",
                        score=primary.score,
                        reason=primary.reason + "+entry-only-policy",
                    )
            else:
                # A: non high-conf → entry set only
                if entry_names and primary.headspace not in entry_names:
                    # if some entry candidate exists in scored, prefer it
                    alt = next((c for c in scored if c.headspace in entry_names), None)
                    if alt is not None:
                        primary = RouteCandidate(
                            headspace=alt.headspace,
                            action="entry",
                            score=alt.score,
                            reason=alt.reason + "+entry-gate",
                        )
                    else:
                        primary = RouteCandidate(
                            headspace=self._pick_default_entry(catalog),
                            action="entry",
                            score=min(primary.score, self.confidence_enter),
                            reason="entry-gate-default",
                        )
                elif primary.action == "tool" and primary.score < self.confidence_direct:
                    # demote incomplete/low tool to entry on that hs (if entry-eligible) or default
                    hs = primary.headspace if primary.headspace in entry_names else self._pick_default_entry(catalog)
                    primary = RouteCandidate(
                        headspace=hs,
                        action="entry",
                        score=primary.score,
                        reason=primary.reason + "+below-direct",
                    )

        # Delegate moment: map entry action to do (peer agent) unless tool
        if moment == "delegate" and primary.action == "entry":
            primary = RouteCandidate(
                headspace=primary.headspace,
                action="do",
                tool=primary.tool,
                args=primary.args,
                score=primary.score,
                reason=primary.reason + "+delegate-do",
            )

        conf = float(primary.score)
        strategy = "l1"
        return RouteDecision(
            primary=primary,
            confidence=conf,
            strategy=strategy,
            notes=primary.reason,
            candidates=tuple(scored[:5]),
            task_hash=th,
        )

    def _pick_default_entry(self, catalog: Sequence[HeadspaceRouteCatalog]) -> str:
        entries = [c.name.lower() for c in catalog if c.is_entry]
        if self.default_entry.lower() in {c.name.lower() for c in catalog}:
            if not entries or self.default_entry.lower() in entries:
                return self.default_entry.lower()
        if entries:
            return entries[0]
        if catalog:
            return catalog[0].name.lower()
        return self.default_entry.lower()

    @staticmethod
    def _as_entry(hs: str, score: float, reason: str) -> RouteCandidate:
        return RouteCandidate(headspace=hs, action="entry", score=score, reason=reason)


def validate_entry_subset(
    enabled: Sequence[str],
    entry: Sequence[str],
) -> List[str]:
    """Return list of error strings; empty means OK. Pure."""
    en = {str(x).strip().lower() for x in enabled if str(x).strip()}
    errs: List[str] = []
    for e in entry:
        key = str(e).strip().lower()
        if not key:
            continue
        if key not in en:
            errs.append(f"entry_headspace '{key}' not in enabled_headspaces")
    return errs


def build_catalog_from_maps(
    *,
    enabled: Sequence[str],
    entry: Sequence[str],
    examples_by_hs: Dict[str, List[str]],
    skills_by_hs: Dict[str, List[Dict[str, Any]]],
    tools_by_hs: Optional[Dict[str, List[str]]] = None,
) -> List[HeadspaceRouteCatalog]:
    """Assemble catalogs from plain dicts (tests + Brain). Pure."""
    entry_set = {str(x).strip().lower() for x in entry if str(x).strip()}
    tools_by_hs = tools_by_hs or {}
    out: List[HeadspaceRouteCatalog] = []
    for name in enabled:
        key = str(name).strip().lower()
        if not key:
            continue
        out.append(
            HeadspaceRouteCatalog(
                name=key,
                examples=list(examples_by_hs.get(key) or examples_by_hs.get(name) or []),
                skills=list(skills_by_hs.get(key) or skills_by_hs.get(name) or []),
                tool_names=list(tools_by_hs.get(key) or tools_by_hs.get(name) or []),
                is_entry=key in entry_set if entry_set else key == "corespace",
            )
        )
    return out
