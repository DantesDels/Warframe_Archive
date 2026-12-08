"""Deterministic promotion of polity and lexicon entities from graph evidence."""

from __future__ import annotations

from ...blueprint import Blueprint
from ..models import Entity, Relation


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
    lex_count = sum(1 for e in entities if e.entity_type == cfg.lexicon_to)
    lex_slots = max(0, cfg.lexicon_min_terms - lex_count)
    lex_ids: set[str] = set()
    if lex_slots > 0:
        candidates = sorted(
            (
                e
                for e in entities
                if e.entity_type in cfg.lexicon_from
                and e.attributes.get(cfg.lexicon_attribute)
            ),
            key=lambda e: e.name.casefold(),
        )
        lex_ids = {e.id for e in candidates[:lex_slots]}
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
