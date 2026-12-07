"""Deterministic FR/EN rule extractor for taxonomy, entities and timelines."""

from __future__ import annotations

import re
from typing import Any

from .models import Entity, Mention, Relation, canonical_key, stable_id
from .noise import clean_entity_surface, is_noisy_entity
from .patterns import (
    ALIAS_RE,
    KIND_CLUES,
    PROPER_NOUN_RE,
    TIMELINE_RE,
)
from .relations import extract_relations

_MAX_ENTITIES_PER_CHUNK = 18
_ALIAS_HINT_RE = re.compile(
    r"(?:a\.?k\.?a|alias|known as|connu sous|surnomm|\(\s*dit\s)",
    re.IGNORECASE,
)
_CLUE_PATTERNS: dict[str, re.Pattern[str]] = {
    kind: re.compile(
        r"\b(?:" + "|".join(re.escape(clue) for clue in clues) + r")\b",
        re.IGNORECASE,
    )
    for kind, clues in KIND_CLUES.items()
}


def extract_chunk_rules(
    chunk_text: str,
    *,
    doc_id: str,
    chunk_id: str,
    url: str = "",
    doc_title: str = "",
    taxonomy: list[str] | None = None,
) -> tuple[list[Entity], list[Relation], list[Mention]]:
    """Extract entities, aliases, timelines, mentions and relations from a chunk."""
    tax = list(taxonomy or [])
    alias_map = _extract_aliases(chunk_text)
    entities_by_key: dict[str, Entity] = {}
    mentions: list[Mention] = []

    def _record_mention(ent: Entity, clean: str, excerpt: str) -> None:
        mid = stable_id("men", ent.id, chunk_id, str(len(mentions)))
        mentions.append(
            Mention(mid, ent.id, clean, doc_id, chunk_id, url, excerpt[:180])
        )

    def _add(
        surface: str, kind: str | None, start: int, end: int,
        conf: float = 0.72, pad: int = 70,
    ) -> None:
        clean = clean_entity_surface(surface)
        key = canonical_key(clean)
        if not key:
            return
        if (existing := entities_by_key.get(key)) is not None:
            existing.mention_count += 1
            _record_mention(existing, clean, _window(chunk_text, start, end, pad))
            return
        if len(entities_by_key) >= _MAX_ENTITIES_PER_CHUNK:
            return
        probe_kind = kind or "person"
        if is_noisy_entity(clean, key, probe_kind):
            return
        win = _window(chunk_text, start, end, pad)
        resolved = kind or _classify(clean, win)
        if resolved != probe_kind and is_noisy_entity(clean, key, resolved):
            return
        ent = Entity(
            stable_id("ent", resolved, key), clean, resolved,
            list(alias_map.get(key, ())), list(tax), conf, "rules",
            [chunk_id], [doc_id], 1,
        )
        entities_by_key[key] = ent
        _record_mention(ent, clean, doc_title if start < 0 else win)

    if doc_title:
        _add(doc_title, _classify(doc_title, chunk_text[:160]), -1, 0, conf=0.88)
    for match in TIMELINE_RE.finditer(chunk_text):
        _add(match.group(1), "timeline", match.start(), match.end(), conf=0.8)
    for match in PROPER_NOUN_RE.finditer(chunk_text):
        _add(match.group(1), None, match.start(), match.end(), conf=0.72, pad=42)

    ents = list(entities_by_key.values())
    rels = extract_relations(chunk_text, ents, doc_id, chunk_id, url)
    return ents, rels, mentions


def _extract_aliases(text: str) -> dict[str, list[str]]:
    if not _ALIAS_HINT_RE.search(text):
        return {}
    aliases: dict[str, list[str]] = {}
    for match in ALIAS_RE.finditer(text):
        primary = clean_entity_surface(match.group(1))
        alt = clean_entity_surface(match.group(2) or match.group(3) or "")
        pkey = canonical_key(primary)
        if pkey and alt and canonical_key(alt) != pkey:
            bucket = aliases.setdefault(pkey, [])
            if alt not in bucket:
                bucket.append(alt)
    return aliases


def _classify(surface: str, context: str) -> str:
    best_kind, best_hits = "concept", 0
    for kind, pat in _CLUE_PATTERNS.items():
        hits = len(pat.findall(surface)) * 3 + len(pat.findall(context))
        if hits > best_hits:
            best_kind, best_hits = kind, hits
    return best_kind


def _window(text: str, start: int, end: int, pad: int = 70) -> str:
    if start < 0:
        return text[:160]
    return " ".join(text[max(0, start - pad) : min(len(text), end + pad)].split())


def doc_taxonomy(doc: dict[str, Any], section: str = "") -> list[str]:
    """Build clean taxonomy tags from document category, type and section."""
    parts = [
        str(doc.get("category") or "").strip(),
        str(doc.get("docType") or "").strip(),
        section.strip(),
    ]
    return list(dict.fromkeys(p for p in parts if p))
