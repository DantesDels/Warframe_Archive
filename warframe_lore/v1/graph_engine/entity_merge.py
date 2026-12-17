"""Entity alias clustering and duplicate fusion for the Reduce phase."""

from __future__ import annotations

from ..scraper.semantic.models import canonical_key, normalize_mixed_script
from .guards.name_keys import (
    ambiguous_character_prefixes,
    character_prefix_subsumed,
    entity_keys,
    has_variant_suffix,
    name_subsumed,
    primary_keys,
)
from .models import Entity

__all__ = ["cluster_entities", "entity_keys"]


def _same_referent(
    group: list[Entity], candidate: Entity, articles: tuple[str, ...],
    titles: tuple[str, ...], variant_suffixes: tuple[str, ...],
    ambiguous_prefixes: set[str],
) -> bool:
    if group[0].entity_type != candidate.entity_type:
        return False
    cand_p = primary_keys(candidate, articles, titles, variant_suffixes)
    cand_all = entity_keys(candidate, articles, titles, variant_suffixes)
    is_char = candidate.entity_type == "character"
    for member in group:
        mem_p = primary_keys(member, articles, titles, variant_suffixes)
        mem_all = entity_keys(member, articles, titles, variant_suffixes)
        if (cand_p & mem_all) or (mem_p & cand_all):
            return True
        if name_subsumed(cand_p, mem_p) or name_subsumed(mem_p, cand_p):
            return True
        if is_char and (
            character_prefix_subsumed(
                cand_p, mem_p, variant_suffixes, ambiguous_prefixes
            )
            or character_prefix_subsumed(
                mem_p, cand_p, variant_suffixes, ambiguous_prefixes
            )
        ):
            return True
    return False


def _merge_group(
    group: list[Entity], variant_suffixes: tuple[str, ...] = ()
) -> Entity:
    is_char = group[0].entity_type == "character"
    group.sort(
        key=lambda e: (
            has_variant_suffix(e.name, variant_suffixes),
            normalize_mixed_script(e.name) != e.name,
            0 if (is_char and 2 <= len(e.name.split()) <= 4) else 1,
            -len(e.facts), -len(e.name),
        )
    )
    lead = group[0]
    lead_name = normalize_mixed_script(lead.name)
    aliases, seen = [], {canonical_key(lead_name)}
    attributes: dict[str, object] = {}
    facts, fact_keys = [], set()
    for entity in group:
        for raw_surface in [entity.name, *entity.aliases]:
            surface = normalize_mixed_script(raw_surface)
            key = canonical_key(surface)
            if key and key not in seen:
                seen.add(key)
                aliases.append(surface)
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
    variant_suffixes: tuple[str, ...] = (),
) -> tuple[list[Entity], dict[str, str]]:
    """Cluster aliased entities without false shared-role transitive snowballs."""
    ambig = ambiguous_character_prefixes(entities, articles, titles, variant_suffixes)
    clusters: list[list[Entity]] = []
    for entity in entities:
        matched = [
            i for i, grp in enumerate(clusters)
            if grp and _same_referent(
                grp, entity, articles, titles, variant_suffixes, ambig
            )
        ]
        if not matched:
            clusters.append([entity])
            continue
        target = matched[0]
        clusters[target].append(entity)
        for other in matched[1:]:
            clusters[target].extend(clusters[other])
            clusters[other] = []
    merged, id_map = [], {}
    for group in clusters:
        if group:
            winner = _merge_group(group, variant_suffixes)
            merged.append(winner)
            for item in group:
                id_map[item.id] = winner.id
    return merged, id_map
