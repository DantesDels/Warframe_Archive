"""Entity alias clustering and duplicate fusion for the Reduce phase."""

from __future__ import annotations

from ..scraper.semantic.models import canonical_key, normalize_mixed_script
from .guards.name_keys import entity_keys, name_subsumed, primary_keys
from .models import Entity, Fact

__all__ = ["cluster_entities", "entity_keys"]


def _same_referent(
    group: list[Entity],
    candidate: Entity,
    articles: tuple[str, ...],
    titles: tuple[str, ...],
) -> bool:
    if group[0].entity_type != candidate.entity_type:
        return False
    cand_primary = primary_keys(candidate, articles, titles)
    cand_all = entity_keys(candidate, articles, titles)
    for member in group:
        member_primary = primary_keys(member, articles, titles)
        if (cand_primary & entity_keys(member, articles, titles)) or (
            member_primary & cand_all
        ):
            return True
        if name_subsumed(cand_primary, member_primary) or name_subsumed(
            member_primary, cand_primary
        ):
            return True
    return False


def _merge_group(group: list[Entity]) -> Entity:
    group.sort(
        key=lambda e: (
            normalize_mixed_script(e.name) != e.name,
            -len(e.facts),
            -len(e.name),
        )
    )
    lead = group[0]
    lead_name = normalize_mixed_script(lead.name)
    aliases: list[str] = []
    seen = {canonical_key(lead_name)}
    for entity in group:
        for raw_surface in [entity.name, *entity.aliases]:
            surface = normalize_mixed_script(raw_surface)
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
            fk = (canonical_key(fact.statement), fact.source_id)
            if fk not in fact_keys:
                fact_keys.add(fk)
                facts.append(fact)
    return Entity(lead.id, lead_name, lead.entity_type, aliases, attributes, facts)


def _merge_attributes(dst: dict[str, object], src: dict[str, object]) -> None:
    for key, val in src.items():
        if val in (None, "", []):
            continue
        existing = dst.get(key)
        if isinstance(existing, list) and isinstance(val, list):
            existing.extend(entry for entry in val if entry not in existing)
        elif existing in (None, "", []):
            dst[key] = list(val) if isinstance(val, list) else val


def cluster_entities(
    entities: list[Entity],
    *,
    articles: tuple[str, ...] = (),
    titles: tuple[str, ...] = (),
) -> tuple[list[Entity], dict[str, str]]:
    """Cluster aliased entities without false shared-role transitive snowballs."""
    clusters: list[list[Entity]] = []
    for entity in entities:
        matched = [
            i
            for i, grp in enumerate(clusters)
            if grp and _same_referent(grp, entity, articles, titles)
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
        if group:
            winner = _merge_group(group)
            merged.append(winner)
            for item in group:
                id_map[item.id] = winner.id
    return merged, id_map
