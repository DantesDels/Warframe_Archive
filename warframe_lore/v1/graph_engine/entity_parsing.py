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


def resolve_entity_type(raw_type: Any, blueprint: Blueprint) -> str:
    """Match declared blueprint entity types case-insensitively (key or label)."""
    cand = str(raw_type or "").strip()
    if cand in blueprint.entity_types:
        return cand
    low = cand.casefold()
    for key, spec in blueprint.entity_types.items():
        if key.casefold() == low or spec.label.casefold() == low:
            return key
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
