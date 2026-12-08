"""Title and alias matching predicates for strictly scoped archive retrieval."""

from __future__ import annotations

import re

from ..graph_engine.triage.record_validators import RESERVED_ARC_LABELS
from ..scraper.semantic.models import canonical_key

AMBIGUOUS_ALIAS_KEYS: frozenset[str] = RESERVED_ARC_LABELS | frozenset({
    "son", "night", "day", "child", "children", "general", "player", "players",
    "relay", "relays", "mother", "father", "brother", "sister", "king", "queen",
    "lord", "master", "captain", "commander", "bleed", "slash", "impact", "void",
    "light", "shadow", "order", "empire", "war", "quotes", "transcript",
})


def contains_exact_phrase(haystack_key: str, needle_key: str) -> bool:
    """Return True when ``needle_key`` occurs as whole tokens in ``haystack_key``."""
    return bool(
        haystack_key
        and needle_key
        and re.search(rf"(?:^|\s){re.escape(needle_key)}(?:\s|$)", haystack_key)
    )


def strict_target_keys(names: list[str]) -> tuple[str, set[str]]:
    """Extract canonical primary name key and filtered non-ambiguous alias keys."""
    if not names:
        return "", set()
    primary = canonical_key(names[0])
    strict = {primary} if primary else set()
    for alias in names[1:]:
        ak = canonical_key(alias)
        if len(ak) >= 4 and ak not in AMBIGUOUS_ALIAS_KEYS:
            strict.add(ak)
    return primary, strict


def title_matches(
    full_t: str, base_t: str, primary: str, strict_keys: set[str]
) -> bool:
    """Return True when normalized entry title strictly matches target entity."""
    if primary and base_t == primary:
        return True
    for tk in strict_keys:
        short_or_ambig = len(tk) <= 3 or tk in AMBIGUOUS_ALIAS_KEYS
        if (base_t == tk) if short_or_ambig else contains_exact_phrase(full_t, tk):
            return True
    return False
