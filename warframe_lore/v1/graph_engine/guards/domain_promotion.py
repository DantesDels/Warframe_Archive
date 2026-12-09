"""Deterministic promotion of polity and lexicon entities from graph evidence."""

from __future__ import annotations

from collections import Counter

from ...blueprint import Blueprint
from ..models import Entity, Relation


def _degree(relations: list[Relation]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for relation in relations:
        counter[relation.source_id_entity] += 1
        counter[relation.target_id_entity] += 1
    return counter


def _is_mechanical(entity: Entity, excluded: tuple[str, ...]) -> bool:
    category = str(entity.attributes.get("category") or "").casefold()
    return bool(category) and any(token in category for token in excluded)


def _definition_is_mechanical(definition: str, hints: tuple[str, ...]) -> bool:
    low = definition.casefold()
    return any(hint in low for hint in hints)


def _lexicon_candidates(
    entities: list[Entity],
    relations: list[Relation],
    blueprint: Blueprint,
) -> set[str]:
    cfg = blueprint.domain_promotion
    degree = _degree(relations)
    defined = sorted(
        (
            e
            for e in entities
            if e.entity_type in cfg.lexicon_from
            and e.attributes.get(cfg.lexicon_attribute)
            and (len(e.facts) >= 1 or degree[e.id] >= 1)
            and not _is_mechanical(e, cfg.lexicon_exclude_categories)
            and not _definition_is_mechanical(
                str(e.attributes.get(cfg.lexicon_attribute) or ""),
                cfg.lexicon_exclude_hints,
            )
        ),
        key=lambda e: (-len(e.facts), e.name.casefold()),
    )
    chosen = {e.id for e in defined}
    return chosen


def promote_domains(
    entities: list[Entity],
    relations: list[Relation],
    blueprint: Blueprint | None,
) -> list[Entity]:
    """Promote governance factions to polity and defined concepts to lexicon."""
    if blueprint is None:
        return entities
    cfg = blueprint.domain_promotion
    governs = {
        r.source_id_entity for r in relations if r.relation_type == cfg.polity_relation
    }
    lex_ids = _lexicon_candidates(entities, relations, blueprint)
    out: list[Entity] = []
    for ent in entities:
        etype = ent.entity_type
        if (
            etype == cfg.polity_from
            and cfg.polity_to in blueprint.entity_types
            and (
                ent.id in governs
                or any(ent.attributes.get(a) for a in cfg.polity_attributes)
            )
        ):
            etype = cfg.polity_to
        elif ent.id in lex_ids and cfg.lexicon_to in blueprint.entity_types:
            etype = cfg.lexicon_to
        out.append(
            Entity(ent.id, ent.name, etype, ent.aliases, ent.attributes, ent.facts)
            if etype != ent.entity_type
            else ent
        )
    return out
