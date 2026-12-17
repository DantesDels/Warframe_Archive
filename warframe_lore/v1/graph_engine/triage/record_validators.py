"""Strict validators for extracted facts, attributes, and era/arc labels."""

from __future__ import annotations

import re

from ...scraper.collect.wikitext.sanitize import sanitize_wikitext
from ...scraper.semantic.models import canonical_key, normalize_mixed_script

_META_LEAK_RE = re.compile(
    r"\b(?:type|chunk|domain|source_id|chunk_id|entity_type|relation_type)\s*=",
    re.IGNORECASE,
)
_KV_CHAIN_RE = re.compile(
    r"^[a-z_]{2,24}\s*=\s*[^;=]+(?:;\s*[a-z_]{2,24}\s*=\s*[^;=]*)*\.?$",
    re.IGNORECASE,
)
_INLINE_KV_LEAK_RE = re.compile(
    r"\b[a-z_]{2,24}\s*=\s*[^;\n]{1,60};\s*[a-z_]{2,24}\s*=",
    re.IGNORECASE,
)
_EMPTY_COPULA_RE = re.compile(
    r"(?:^|\b)(?:is|are|was|were|est|sont|était|étaient)"
    r"(?:\s+(?:a|an|the|un|une|le|la|les|des))?\s*[—–\-:;.]*\s*$",
    re.IGNORECASE,
)
_CHUNK_LABEL_RE = re.compile(
    r"^(?:c\d+(?:[\s,;/|-]*c\d+)*|chunk\s*\d+)$", re.IGNORECASE
)
_VERSION_LABEL_RE = re.compile(
    r"^(?:[vV]?\d+(?:\.\d+)+[a-z]?|(?:update|hotfix|patch|version|build)\s*\d+(?:\.\d+)*)$",
    re.IGNORECASE,
)
_REAL_DATE_RE = re.compile(
    r"^(?:\d{4}-\d{2}-\d{2}(?:[T\s].*)?|\d{1,2}/\d{1,2}/\d{2,4})$"
)
_IN_UNIVERSE_DATE_HINT_RE = re.compile(
    r"\b(?:era|ère|ere|age|âge|cycle|epoch|an|year|av\.|ap\.|bce|ce)\b",
    re.IGNORECASE,
)
_NON_WORD_ONLY_RE = re.compile(r"^[\W_]+$")
_LEAK_ASSIGN_RE = re.compile(r"\b[\w.-]{2,32}\s*=")

RESERVED_ARC_LABELS: frozenset[str] = frozenset(
    {
        "arc",
        "arcs",
        "character",
        "characters",
        "personnage",
        "personnages",
        "event",
        "events",
        "evenement",
        "evenements",
        "faction",
        "factions",
        "location",
        "locations",
        "lieu",
        "lieux",
        "lexicon",
        "lexique",
        "concept",
        "concepts",
        "polity",
        "politics",
        "systeme politique",
        "era",
        "eras",
        "ere",
        "eres",
        "timeline",
        "chronology",
        "chronologie",
        "history",
        "histoire",
        "lore",
        "story",
        "game",
        "universe",
        "world",
        "quest",
        "quests",
        "quete",
        "quetes",
        "mission",
        "missions",
        "enemy",
        "enemies",
        "weapon",
        "weapons",
        "item",
        "items",
        "unit",
        "units",
        "none",
        "null",
        "n a",
        "na",
        "unknown",
        "inconnu",
        "non datee",
        "aliases",
        "general",
        "other",
        "misc",
        "tbd",
        "default",
    }
)
RESERVED_ATTR_KEYS: frozenset[str] = frozenset(
    {
        "type",
        "chunk",
        "domain",
        "source_id",
        "chunk_id",
        "ref",
        "id",
    }
)


def looks_like_attr_pairs(text: str) -> bool:
    """Return True when ``text`` is a semicolon-delimited ``key=val`` attribute cell."""
    stripped = text.strip().rstrip(".")
    return bool(stripped and "=" in stripped and _KV_CHAIN_RE.match(stripped))


def clean_plain_label(raw: str) -> str:
    """Strip wikilinks, stray brackets and HTML markup from names, aliases or roles."""
    text = str(raw or "").strip()
    if not text or _INLINE_KV_LEAK_RE.search(text) or looks_like_attr_pairs(text):
        return ""
    cleaned = sanitize_wikitext(normalize_mixed_script(text), preserve_wikilinks=False)
    cleaned = re.sub(r"[\[\]<>]", "", cleaned)
    cleaned = " ".join(cleaned.split()).strip(" ,;|")
    return "" if not cleaned or _NON_WORD_ONLY_RE.match(cleaned) else cleaned


def clean_fact_statement(raw: str) -> str:
    """Sanitize a fact/summary statement and reject leaked metadata or empty stubs."""
    if not raw:
        return ""
    stripped = raw.strip()
    bad_head = stripped.startswith(";") or bool(_CHUNK_LABEL_RE.match(stripped))
    bad_kv = (
        bool(_META_LEAK_RE.search(stripped))
        or bool(_INLINE_KV_LEAK_RE.search(stripped))
        or looks_like_attr_pairs(stripped)
    )
    if bad_head or bad_kv:
        return ""
    san = sanitize_wikitext(normalize_mixed_script(stripped), preserve_wikilinks=False)
    cleaned = " ".join(san.split()).strip()
    if not cleaned or len(cleaned) < 6:
        return ""
    if (
        _META_LEAK_RE.search(cleaned)
        or _INLINE_KV_LEAK_RE.search(cleaned)
        or _EMPTY_COPULA_RE.search(cleaned)
    ):
        return ""
    if cleaned.endswith(("—", "–", "-")) and len(cleaned.split()) <= 5:
        return ""
    return cleaned


def clean_evolution_note(raw: str) -> str:
    """Sanitize a relation evolution/evidence note and drop protocol leaks."""
    text = str(raw or "").strip()
    if not text or _LEAK_ASSIGN_RE.search(text) or _META_LEAK_RE.search(text):
        return ""
    san = sanitize_wikitext(normalize_mixed_script(text), preserve_wikilinks=False)
    clean = " ".join(san.split()).strip()
    return "" if (not clean or looks_like_attr_pairs(clean)) else clean[:400]


def clean_arc_or_era_label(raw: str) -> str:
    """Validate an era/arc label; return ``''`` for chunk refs, versions or types."""
    raw_s = str(raw or "").strip()
    if not raw_s or raw_s.startswith(";"):
        return ""
    clean = normalize_mixed_script(raw_s.strip(" ,\"'"))
    if (
        len(clean) < 2
        or "<" in clean
        or "=" in clean
        or ";" in clean
        or _NON_WORD_ONLY_RE.match(clean)
        or _CHUNK_LABEL_RE.match(clean)
        or _VERSION_LABEL_RE.match(clean)
    ):
        return ""
    if _REAL_DATE_RE.match(clean) and not _IN_UNIVERSE_DATE_HINT_RE.search(clean):
        return ""
    ckey = canonical_key(clean)
    if not ckey or ckey in RESERVED_ARC_LABELS or _CHUNK_LABEL_RE.match(ckey):
        return ""
    return clean
