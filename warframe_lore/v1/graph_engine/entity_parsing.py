"""Entity parsing from LLM JSON, validated against the blueprint."""

from __future__ import annotations

from typing import Any

from ..blueprint import Blueprint
from ..scraper.semantic.models import canonical_key, stable_id
from .models import Entity, Fact


def valid_source_id(raw: Any, alias_map: dict[str, str], fallback: str) -> str:
    """Resolve short chunk refs (``C0``) or full provenance ids, else fall back."""
    candidate = str(raw or "").strip()
    if candidate in alias_map:
        return alias_map[candidate]
    upper = candidate.upper()
    if upper in alias_map:
        return alias_map[upper]
    return fallback


_UNIVERSAL_TYPE_SYNONYMS: dict[str, str] = {
    "person": "character",
    "npc": "character",
    "hero": "character",
    "protagonist": "character",
    "antagonist": "character",
    "leader": "character",
    "deity": "character",
    "organization": "faction",
    "organisation": "faction",
    "group": "faction",
    "order": "faction",
    "syndicate": "faction",
    "guild": "faction",
    "clan": "faction",
    "species": "faction",
    "race": "faction",
    "place": "location",
    "planet": "location",
    "world": "location",
    "city": "location",
    "region": "location",
    "sector": "location",
    "battle": "event",
    "war": "event",
    "incident": "event",
    "treaty": "event",
    "cataclysm": "event",
    "quest": "arc",
    "storyline": "arc",
    "saga": "arc",
    "chapter": "arc",
    "campaign": "arc",
    "empire": "polity",
    "kingdom": "polity",
    "republic": "polity",
    "regime": "polity",
    "government": "polity",
    "state": "polity",
    "technology": "concept",
    "phenomenon": "concept",
    "magic": "concept",
    "science": "concept",
    "system": "concept",
    "artifact": "concept",
    "disease": "concept",
    "term": "lexicon",
    "glossary": "lexicon",
    "title": "lexicon",
}


def resolve_entity_type(raw_type: Any, blueprint: Blueprint) -> str:
    """Match declared blueprint entity types (exact, label, or universal synonym)."""
    cand = str(raw_type or "").strip()
    if cand in blueprint.entity_types:
        return cand
    low = cand.casefold().rstrip("s")
    for key, spec in blueprint.entity_types.items():
        if key.casefold() == low or spec.label.casefold().rstrip("s") == low:
            return key
    mapped = (
        _UNIVERSAL_TYPE_SYNONYMS.get(cand.casefold())
        or _UNIVERSAL_TYPE_SYNONYMS.get(low)
    )
    if mapped and mapped in blueprint.entity_types:
        return mapped
    return ""


def parse_entities(
    data: dict[str, Any],
    blueprint: Blueprint,
    alias_map: dict[str, str],
    fallback: str,
) -> dict[str, Entity]:
    """Build the batch entity table keyed by canonical name."""
    by_key: dict[str, Entity] = {}
    for raw in data.get("entities") or []:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or "").strip()
        entity_type = resolve_entity_type(raw.get("type"), blueprint)
        key = canonical_key(name)
        if not key or not entity_type:
            continue
        raw_attrs = raw.get("attributes")
        attrs_in: dict[str, Any] = raw_attrs if isinstance(raw_attrs, dict) else {}
        cat_hint = str(attrs_in.get("category") or raw.get("category") or "")
        spec = blueprint.entity_types[entity_type]
        if spec.is_excluded(name, cat_hint):
            retarget = spec.reclassify_excluded_to
            if retarget and retarget in blueprint.entity_types:
                entity_type = retarget
            else:
                continue
        entity = by_key.get(key)
        if entity is None:
            entity = Entity(
                id=stable_id("ent", entity_type, key),
                name=name,
                entity_type=entity_type,
            )
            by_key[key] = entity
        for alias in raw.get("aliases") or []:
            surface = str(alias).strip()
            if surface and surface != entity.name and surface not in entity.aliases:
                entity.aliases.append(surface)
        if isinstance(raw.get("attributes"), dict):
            for k, v in raw["attributes"].items():
                if v not in (None, "", []):
                    entity.attributes[str(k)] = v
        summary = str(raw.get("summary") or raw.get("description") or "").strip()
        if summary:
            entity.attributes.setdefault("summary", summary)
        for fact in _iter_facts(raw.get("facts"), alias_map, fallback):
            entity.facts.append(fact)
    return by_key


def _iter_facts(
    raw_facts: Any, alias_map: dict[str, str], fallback: str
) -> list[Fact]:
    out: list[Fact] = []
    for item in raw_facts or []:
        if isinstance(item, str) and item.strip():
            out.append(Fact(statement=item.strip(), source_id=fallback))
        elif isinstance(item, dict):
            stmt = str(item.get("statement") or item.get("text") or "").strip()
            if stmt:
                out.append(
                    Fact(
                        statement=stmt,
                        source_id=valid_source_id(
                            item.get("source_id"), alias_map, fallback
                        ),
                        arc_or_context=str(item.get("arc") or "").strip(),
                    )
                )
    return out
