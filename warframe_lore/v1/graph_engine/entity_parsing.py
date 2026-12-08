"""Entity parsing from LLM records, strictly validated against the blueprint."""

from __future__ import annotations

from typing import Any

from ..blueprint import Blueprint
from ..scraper.semantic.models import canonical_key, normalize_mixed_script, stable_id
from .models import Entity, Fact
from .triage.record_validators import (
    RESERVED_ARC_LABELS,
    RESERVED_ATTR_KEYS,
    clean_arc_or_era_label,
    clean_fact_statement,
)


def valid_source_id(raw: Any, alias_map: dict[str, str], fallback: str) -> str:
    """Resolve short chunk refs (``C0``) or full provenance ids, else fall back."""
    cand = str(raw or "").strip()
    return alias_map.get(cand) or alias_map.get(cand.upper(), fallback)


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
    mapped = _UNIVERSAL_TYPE_SYNONYMS.get(
        cand.casefold()
    ) or _UNIVERSAL_TYPE_SYNONYMS.get(low)
    return mapped if (mapped and mapped in blueprint.entity_types) else ""


def parse_entities(
    data: dict[str, Any], blueprint: Blueprint,
    alias_map: dict[str, str], fallback: str,
) -> dict[str, Entity]:
    """Build the batch entity table keyed by canonical name."""
    by_key: dict[str, Entity] = {}
    stopwords = blueprint.linker_stopwords | RESERVED_ARC_LABELS
    for raw in data.get("entities") or []:
        if not isinstance(raw, dict):
            continue
        name = normalize_mixed_script(str(raw.get("name") or "").strip())
        etype = resolve_entity_type(raw.get("type"), blueprint)
        key = canonical_key(name)
        if not key or not etype or name.startswith(";") or key in RESERVED_ARC_LABELS:
            continue
        if etype == "arc" and not clean_arc_or_era_label(name):
            continue
        raw_attrs = raw.get("attributes")
        attrs_in: dict[str, Any] = raw_attrs if isinstance(raw_attrs, dict) else {}
        cat_hint = str(attrs_in.get("category") or raw.get("category") or "")
        facts = _iter_facts(raw.get("facts"), alias_map, fallback)
        raw_sum = str(
            raw.get("summary")
            or raw.get("description")
            or attrs_in.get("summary")
            or ""
        )
        summary = clean_fact_statement(raw_sum)
        probe_sum = summary or (facts[0].statement if facts else raw_sum)
        spec = blueprint.entity_types[etype]
        if spec.should_drop(name, cat_hint, probe_sum):
            continue
        if spec.is_excluded(name, cat_hint, probe_sum):
            if spec.reclassify_excluded_to in blueprint.entity_types:
                etype = spec.reclassify_excluded_to
            else:
                continue
        entity = by_key.setdefault(
            key, Entity(stable_id("ent", etype, key), name, etype)
        )
        for alias in raw.get("aliases") or []:
            s = normalize_mixed_script(str(alias).strip())
            ak = canonical_key(s)
            if (
                len(s) >= 3
                and not s.startswith(";")
                and ak
                and ak != key
                and s.casefold() not in stopwords
                and ak not in stopwords
                and s not in entity.aliases
            ):
                entity.aliases.append(s)
        _merge_clean_attrs(entity.attributes, attrs_in)
        if summary:
            entity.attributes.setdefault("summary", summary)
        entity.facts.extend(facts)
    return by_key


def _merge_clean_attrs(dst: dict[str, Any], src: dict[str, Any]) -> None:
    for raw_k, val in src.items():
        k = str(raw_k).strip()
        if not k or k.lower() in RESERVED_ATTR_KEYS or val in (None, "", []):
            continue
        if k.lower() in {"era", "arc", "date"}:
            val = clean_arc_or_era_label(str(val))
        elif k.lower() in {"summary", "definition"}:
            val = clean_fact_statement(str(val))
        elif isinstance(val, str):
            val = normalize_mixed_script(val)
        if val not in (None, "", []):
            dst[k] = val


def _iter_facts(raw_facts: Any, alias_map: dict[str, str], fallback: str) -> list[Fact]:
    out: list[Fact] = []
    for item in raw_facts or []:
        if isinstance(item, str) and (stmt := clean_fact_statement(item)):
            out.append(Fact(statement=stmt, source_id=fallback))
        elif isinstance(item, dict) and (
            stmt := clean_fact_statement(
                str(item.get("statement") or item.get("text") or "")
            )
        ):
            sid = valid_source_id(item.get("source_id"), alias_map, fallback)
            arc = clean_arc_or_era_label(str(item.get("arc") or ""))
            out.append(Fact(statement=stmt, source_id=sid, arc_or_context=arc))
    return out
