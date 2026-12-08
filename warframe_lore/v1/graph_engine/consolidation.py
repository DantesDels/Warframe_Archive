"""Reduce phase: global relation resolution and graph consolidation."""

from __future__ import annotations

from ..blueprint import Blueprint
from ..scraper.semantic.models import canonical_key, normalize_mixed_script
from .entity_merge import cluster_entities, entity_keys
from .graph import KnowledgeGraph
from .models import Entity, ExtractedBatch, Fact, Relation, SourceExcerpt
from .relation_merge import merge_relations
from .triage.record_validators import (
    RESERVED_ARC_LABELS,
    RESERVED_ATTR_KEYS,
    clean_arc_or_era_label,
    clean_fact_statement,
)


def _resolve_pending(
    batches: list[ExtractedBatch], entities: list[Entity]
) -> list[Relation]:
    key_to_id: dict[str, str] = {}
    for entity in entities:
        for key in entity_keys(entity):
            key_to_id.setdefault(key, entity.id)
    resolved: list[Relation] = []
    for batch in batches:
        for p in batch.unresolved_relations:
            src = key_to_id.get(canonical_key(p.source_name))
            tgt = key_to_id.get(canonical_key(p.target_name))
            if src and tgt and src != tgt:
                arc = clean_arc_or_era_label(p.arc_or_context)
                resolved.append(
                    Relation(
                        src,
                        tgt,
                        p.relation_type,
                        arc,
                        p.dynamic_or_evolution,
                        list(p.source_ids),
                    )
                )
    return resolved


def _sanitize_cached_entity(ent: Entity, blueprint: Blueprint | None) -> Entity | None:
    name = normalize_mixed_script(ent.name)
    ckey = canonical_key(name)
    etype = ent.entity_type
    if not ckey or name.startswith(";") or ckey in RESERVED_ARC_LABELS:
        return None
    if etype == "arc" and not clean_arc_or_era_label(name):
        return None
    sw = (
        blueprint.linker_stopwords if blueprint else frozenset()
    ) | RESERVED_ARC_LABELS
    facts = [
        Fact(s, f.source_id, clean_arc_or_era_label(f.arc_or_context))
        for f in ent.facts
        if (s := clean_fact_statement(f.statement))
    ]
    attrs: dict[str, object] = {}
    for k, v in ent.attributes.items():
        kl = k.lower()
        if kl in RESERVED_ATTR_KEYS or v in (None, "", []):
            continue
        if kl in {"era", "arc", "date"}:
            v = clean_arc_or_era_label(str(v))
        elif kl in {"summary", "definition"}:
            v = clean_fact_statement(str(v))
        if v not in (None, "", []):
            attrs[k] = v
    cat = str(attrs.get("category") or ent.attributes.get("category") or "")
    probe = str(attrs.get("summary") or (facts[0].statement if facts else ""))
    if (
        blueprint is not None
        and (spec := blueprint.entity_types.get(etype)) is not None
    ):
        if spec.should_drop(name, cat, probe):
            return None
        if spec.is_excluded(name, cat, probe):
            if spec.reclassify_excluded_to not in blueprint.entity_types:
                return None
            etype = spec.reclassify_excluded_to
    aliases = [
        s
        for a in ent.aliases
        if len(s := normalize_mixed_script(a)) >= 3
        and s.casefold() not in sw
        and canonical_key(s) not in sw
    ]
    return Entity(ent.id, name, etype, aliases=aliases, attributes=attrs, facts=facts)


def consolidate(
    batches: list[ExtractedBatch],
    sources: dict[str, SourceExcerpt],
    blueprint: Blueprint | None = None,
) -> KnowledgeGraph:
    """Fuse every Map result into one consolidated knowledge graph."""
    raw_entities = [
        c for b in batches for e in b.entities
        if (c := _sanitize_cached_entity(e, blueprint)) is not None
    ]
    entities, id_map = cluster_entities(raw_entities)
    valid_ids = {e.id for e in entities}
    all_rels = [
        Relation(
            r.source_id_entity, r.target_id_entity, r.relation_type,
            clean_arc_or_era_label(r.arc_or_context),
            r.dynamic_or_evolution, list(r.source_ids),
        )
        for b in batches for r in b.relations
    ] + _resolve_pending(batches, entities)
    relations = [
        r for r in merge_relations(all_rels, id_map)
        if r.source_id_entity in valid_ids and r.target_id_entity in valid_ids
    ]
    entities.sort(key=lambda e: (-len(e.facts), e.name.casefold()))
    return KnowledgeGraph({e.id: e for e in entities}, relations, sources)
