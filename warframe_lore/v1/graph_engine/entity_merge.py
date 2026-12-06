"""Entity alias clustering and duplicate fusion for the Reduce phase."""

from __future__ import annotations

from ..scraper.semantic.models import canonical_key
from .models import Entity, Fact


def entity_keys(entity: Entity) -> set[str]:
    """Canonical matching keys for one entity (name, aliases, plurals, articles)."""
    keys: set[str] = set()
    for surface in [entity.name, *entity.aliases]:
        key = canonical_key(surface)
        if not key:
            continue
        variants = {key}
        if key.startswith("the ") and len(key) > 6:
            variants.add(key[4:])
        for v in list(variants):
            keys.add(v)
            if len(v) > 4 and v.endswith("s"):
                keys.add(v[:-1])
    return keys


def _primary_keys(entity: Entity) -> set[str]:
    key = canonical_key(entity.name)
    if not key:
        return set()
    return {key, key[:-1]} if len(key) > 4 and key.endswith("s") else {key}


def _same_referent(group: list[Entity], candidate: Entity) -> bool:
    if group[0].entity_type != candidate.entity_type:
        return False
    cand_primary = _primary_keys(candidate)
    cand_all = entity_keys(candidate)
    for member in group:
        mem_primary = _primary_keys(member)
        mem_all = entity_keys(member)
        if (cand_primary & mem_all) or (mem_primary & cand_all):
            return True
    return False


def _merge_group(group: list[Entity]) -> Entity:
    group.sort(key=lambda e: (-len(e.facts), -len(e.name)))
    lead = group[0]
    aliases: list[str] = []
    seen = {canonical_key(lead.name)}
    for entity in group:
        for surface in [entity.name, *entity.aliases]:
            key = canonical_key(surface)
            if key and key not in seen:
                seen.add(key)
                aliases.append(surface)
    attributes: dict[str, object] = {}
    facts: list[Fact] = []
    fact_keys: set[tuple[str, str]] = set()
    for entity in group:
        _merge_attributes(attributes, entity.attributes)
        for fact in entity.facts:
            fact_key = (canonical_key(fact.statement), fact.source_id)
            if fact_key not in fact_keys:
                fact_keys.add(fact_key)
                facts.append(fact)
    return Entity(
        id=lead.id,
        name=lead.name,
        entity_type=lead.entity_type,
        aliases=aliases,
        attributes=attributes,
        facts=facts,
    )


def _merge_attributes(dst: dict[str, object], src: dict[str, object]) -> None:
    for key, val in src.items():
        if val in (None, "", []):
            continue
        existing = dst.get(key)
        if isinstance(existing, list) and isinstance(val, list):
            for entry in val:
                if entry not in existing:
                    existing.append(entry)
        elif existing in (None, "", []):
            dst[key] = list(val) if isinstance(val, list) else val


def cluster_entities(entities: list[Entity]) -> tuple[list[Entity], dict[str, str]]:
    """Cluster aliased entities without false shared-role transitive snowballs."""
    clusters: list[list[Entity]] = []
    for entity in entities:
        matched = [
            idx
            for idx, grp in enumerate(clusters)
            if grp and _same_referent(grp, entity)
        ]
        if not matched:
            clusters.append([entity])
            continue
        target = matched[0]
        clusters[target].append(entity)
        for other in matched[1:]:
            clusters[target].extend(clusters[other])
            clusters[other] = []
    merged: list[Entity] = []
    id_map: dict[str, str] = {}
    for group in clusters:
        if not group:
            continue
        winner = _merge_group(group)
        merged.append(winner)
        for item in group:
            id_map[item.id] = winner.id
    return merged, id_map
