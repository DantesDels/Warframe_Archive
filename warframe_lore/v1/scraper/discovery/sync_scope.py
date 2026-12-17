"""Universal synchronization options: declarative sorting and narrative scope."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from ...blueprint import load_default_blueprint
from ...graph_engine.triage.filters import (
    NoisePolicy,
    is_noise_document,
    noise_policy_from_blueprint,
)
from .models import Candidate

SORT_MODES = ("score", "authority", "freshness", "title")
SCOPE_MODES = ("standard", "prequels_sequels", "arc")
_FALLBACK_QUERIES = (
    "prequel origins",
    "sequel continuation",
    "spin-off chronicle",
)
_FALLBACK_TERMS = (
    "prequel",
    "prequels",
    "sequel",
    "sequels",
    "origin",
    "origins",
    "spin-off",
    "spinoff",
    "prologue",
    "epilogue",
    "continuation",
)
_FALLBACK_SIGNALS = (
    "lore",
    "story",
    "history",
    "chronology",
    "timeline",
    "quest",
    "quests",
    "arc",
    "saga",
    "chronicle",
    "codex",
    "biography",
)


@lru_cache(maxsize=1)
def sync_policy() -> tuple[
    NoisePolicy, tuple[tuple[str, ...], ...], frozenset[str], frozenset[str]
]:
    """Load declarative noise policy and narrative sync tokens from blueprint YAML."""
    bp = load_default_blueprint()
    cf = bp.content_filters
    raw_q = cf.get("sync_prequel_sequel_queries") or _FALLBACK_QUERIES
    queries = tuple(tuple(q.split()) for q in raw_q if q.strip())
    raw_t = cf.get("sync_prequel_sequel_terms") or _FALLBACK_TERMS
    raw_s = cf.get("sync_narrative_signals") or _FALLBACK_SIGNALS
    terms = frozenset(t.lower() for t in raw_t)
    sigs = frozenset(s.lower() for s in raw_s)
    return noise_policy_from_blueprint(bp), queries, terms, sigs


@dataclass(frozen=True)
class SyncOptions:
    """User-selected sorting and narrative scope for universe synchronization."""

    sort_by: str = "score"
    scope_mode: str = "standard"
    arc_focus: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"sort_by": self.sort_by, "scope_mode": self.scope_mode,
                "arc_focus": self.arc_focus}

    @classmethod
    def from_mapping(cls, raw: Any) -> SyncOptions:
        if isinstance(raw, cls) or not isinstance(raw, dict):
            return raw if isinstance(raw, cls) else cls()
        s = str(raw.get("sort_by", "score")).strip().lower()
        m = str(raw.get("scope_mode", "standard")).strip().lower()
        return cls(
            s if s in SORT_MODES else "score",
            m if m in SCOPE_MODES else "standard",
            str(raw.get("arc_focus", "")).strip(),
        )


def parse_sync_options(uni: dict[str, Any], cfg: dict[str, Any]) -> SyncOptions:
    """Resolve SyncOptions from discovery cfg or persisted universe settings."""
    return SyncOptions.from_mapping(cfg.get("sync_options") or uni.get("sync_options"))


def arc_keywords(arc_focus: str) -> list[str]:
    """Extract normalized tokens from a free-text narrative arc focus."""
    words = (w.strip(" ,.;:!?()[]\"'") for w in arc_focus.split())
    return list(dict.fromkeys(w for w in words if len(w) >= 3))[:6]


def build_query_batches(
    base_keywords: list[str], options: SyncOptions
) -> list[list[str]]:
    """Build one or more keyword query batches according to narrative scope."""
    base = list(base_keywords)
    if options.scope_mode == "prequels_sequels":
        _, queries, _, _ = sync_policy()
        batches = [base] if base else []
        for suffix in queries:
            batch = list(dict.fromkeys([*base[:3], *suffix]))
            if batch and batch not in batches:
                batches.append(batch)
        return batches or [base]
    if options.scope_mode == "arc" and (focus := arc_keywords(options.arc_focus)):
        focused = list(dict.fromkeys([*base[:2], *focus]))
        return [focused, base] if base and base != focused else [focused]
    return [base]


def apply_scope_boost(candidate: Candidate, options: SyncOptions) -> Candidate:
    """Boost score and annotate metadata when candidate matches the active scope."""
    noise_pol, _, ps_terms, nar_sigs = sync_policy()
    if is_noise_document(
        candidate.title, candidate.location, candidate.proof, policy=noise_pol
    ):
        return candidate
    haystack = f"{candidate.title} {candidate.location}".lower()
    nar_bonus = 0.04 if any(sig in haystack for sig in nar_sigs) else 0.0
    if options.scope_mode == "arc":
        tokens = [w.lower() for w in arc_keywords(options.arc_focus)]
        if tokens and (hits := sum(1 for tok in tokens if tok in haystack)):
            ratio = round(hits / len(tokens), 3)
            meta = {**candidate.metadata, "sync_scope": "arc"}
            meta["arc_focus"] = options.arc_focus
            sc = round(min(1.0, candidate.score + 0.18 * ratio + nar_bonus), 3)
            bd = {**candidate.score_breakdown, "arc_match": ratio}
            return replace(candidate, score=sc, score_breakdown=bd, metadata=meta)
    elif options.scope_mode == "prequels_sequels" and any(
        t in haystack for t in ps_terms
    ):
        sc = round(min(1.0, candidate.score + 0.08 + nar_bonus), 3)
        bd = {**candidate.score_breakdown, "series_expansion": 1.0}
        meta = {**candidate.metadata, "sync_scope": "prequels_sequels"}
        return replace(candidate, score=sc, score_breakdown=bd, metadata=meta)
    return candidate


def sort_candidates(items: list[Candidate], sort_by: str) -> list[Candidate]:
    """Sort Candidate objects according to the selected sort mode."""
    return sorted(
        items, key=lambda c: _sort_key(c.score, c.score_breakdown, c.title, sort_by)
    )


def sort_candidate_dicts(items: list[dict[str, Any]], by: str) -> list[dict[str, Any]]:
    """Sort persisted workspace candidate dicts with the same sort modes."""
    return sorted(items, key=lambda d: _dict_key(d, by))


def _dict_key(d: dict[str, Any], by: str) -> tuple[Any, ...]:
    bd = d["scoreBreakdown"] if isinstance(d.get("scoreBreakdown"), dict) else {}
    return _sort_key(float(d.get("score", 0.0) or 0.0), bd, str(d.get("title", "")), by)


def _sort_key(
    score: float, bd: dict[str, Any], title: str, sort_by: str
) -> tuple[Any, ...]:
    folded = title.casefold()
    if sort_by in ("authority", "freshness"):
        return (-float(bd.get(sort_by, 0.0) or 0.0), -score, folded)
    return (folded, -score) if sort_by == "title" else (-score, folded)
