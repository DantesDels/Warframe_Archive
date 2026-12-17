"""Title and alias matching predicates for strictly scoped archive retrieval."""

from __future__ import annotations

import re
from typing import Any

from ..graph_engine.triage.record_validators import RESERVED_ARC_LABELS
from ..scraper.semantic.models import canonical_key

AMBIGUOUS_ALIAS_KEYS: frozenset[str] = RESERVED_ARC_LABELS | frozenset({
    "son", "night", "day", "child", "children", "general", "player", "players",
    "relay", "relays", "mother", "father", "brother", "sister", "king", "queen",
    "lord", "master", "captain", "commander", "bleed", "slash", "impact", "void",
    "light", "shadow", "order", "empire", "war", "quotes", "transcript",
})
_NARRATIVE_SUBPAGE_SUFFIXES = frozenset({
    "quotes", "quote", "transcript", "lore", "codex", "history", "biography",
    "story", "chronology", "dialogue", "dialogues",
})
_LEADING_ARTICLES = ("the ", "le ", "la ", "les ")


def strip_leading_article(key: str) -> str:
    """Drop a single leading definite article from a canonical key."""
    for art in _LEADING_ARTICLES:
        if key.startswith(art) and len(key) > len(art) + 2:
            return key[len(art) :]
    return key


def entry_subject_keys(title: str) -> tuple[str, str]:
    """Return ``(full_title_key, base_subject_key)`` for an archive entry title."""
    raw = str(title or "").strip()
    if " — " in raw:
        raw = raw.split(" — ", 1)[1].strip()
    base = raw.split("/", 1)[0].split("(", 1)[0].strip()
    return canonical_key(title), canonical_key(base)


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


def _matches_one_key(full_t: str, base_t: str, target_key: str) -> bool:
    if not target_key:
        return False
    norm_base = strip_leading_article(base_t)
    norm_target = strip_leading_article(target_key)
    if base_t == target_key or (len(norm_target) >= 4 and norm_base == norm_target):
        return True
    if len(target_key) <= 3 or target_key in AMBIGUOUS_ALIAS_KEYS:
        return False
    if contains_exact_phrase(full_t, target_key) or contains_exact_phrase(
        base_t, target_key
    ):
        return True
    for candidate_full in (full_t, strip_leading_article(full_t)):
        for needle in (target_key, norm_target):
            if len(needle) >= 4 and candidate_full.startswith(f"{needle} "):
                tail = candidate_full[len(needle) :].strip()
                if tail in _NARRATIVE_SUBPAGE_SUFFIXES:
                    return True
    return False


def usable_entry_body(entry: Any, policy: Any) -> str:
    """Return stripped narrative body when entry passes noise filters, else ``''``."""
    from ..graph_engine.triage.filters import is_noise_document
    from ..scraper.collect.wikitext.sanitize import strip_non_narrative_sections

    if is_noise_document(
        entry.title, entry.url, entry.text, entry.category, policy=policy
    ):
        return ""
    clean = strip_non_narrative_sections(entry.text).strip()
    if len(clean) < 30 or is_noise_document(
        entry.title, entry.url, clean, entry.category, policy=policy
    ):
        return ""
    return clean


def title_matches(
    full_t: str, base_t: str, primary: str, strict_keys: set[str]
) -> bool:
    """Return True when normalized entry title strictly owns target entity."""
    if primary and _matches_one_key(full_t, base_t, primary):
        return True
    return any(_matches_one_key(full_t, base_t, tk) for tk in strict_keys)
