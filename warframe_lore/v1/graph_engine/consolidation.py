"""Reduce phase: global relation resolution and graph consolidation."""

from __future__ import annotations

from typing import Any

from ..blueprint import Blueprint
from ..scraper.semantic.models import canonical_key
from .entity_merge import cluster_entities, entity_keys
from .graph import KnowledgeGraph
from .guards.alias_corpus import AliasCorpusIndex
from .guards.alias_rules import sanitize_aliases
from .guards.domain_promotion import promote_domains
from .guards.entity_sanitize import sanitize_cached_entity
from .guards.name_dedupe import dedupe_cross_type
from .models import Entity, ExtractedBatch, Relation, SourceExcerpt
from .relation_merge import merge_relations
from .triage.filters import is_noise_document, noise_policy_from_blueprint
from .triage.record_validators import clean_arc_or_era_label, clean_evolution_note


def _resolve_pending(
    batches: list[ExtractedBatch],
    entities: list[Entity],
    articles: tuple[str, ...],
    titles: tuple[str, ...],
) -> list[Relation]:
    key_to_id: dict[str, str] = {}
    for entity in entities:
        for key in entity_keys(entity, articles, titles):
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
                        clean_evolution_note(p.dynamic_or_evolution),
                        list(p.source_ids),
                    )
                )
    return resolved


def _corpus(
    sources: dict[str, SourceExcerpt], archive_store: Any = None
) -> AliasCorpusIndex | None:
    entries = getattr(archive_store, "entries", None) or ()
    if not sources and not entries:
        return None
    return AliasCorpusIndex.from_sources(sources, archive_entries=entries)


def _filter_sources(
    sources: dict[str, SourceExcerpt], blueprint: Blueprint | None
) -> tuple[dict[str, SourceExcerpt], set[str]]:
    pol = noise_policy_from_blueprint(blueprint)
    noisy = {
        cid for cid, s in sources.items()
        if is_noise_document(s.document_title, s.url, s.text, policy=pol)
    }
    return {c: s for c, s in sources.items() if c not in noisy}, noisy


def consolidate(
    batches: list[ExtractedBatch],
    sources: dict[str, SourceExcerpt],
    blueprint: Blueprint | None = None,
    *,
    archive_store: Any = None,
) -> KnowledgeGraph:
    """Fuse every Map result into one consolidated knowledge graph."""
    clean_srcs, noisy_ids = _filter_sources(sources, blueprint)
    raw_entities: list[Entity] = []
    for b in batches:
        for e in b.entities:
            c = sanitize_cached_entity(e, blueprint)
            if c is None:
                continue
            if noisy_ids and c.facts:
                kept_f = [f for f in c.facts if f.source_id not in noisy_ids]
                if not kept_f:
                    continue
                c = Entity(c.id, c.name, c.entity_type, c.aliases, c.attributes, kept_f)
            raw_entities.append(c)
    corpus = _corpus(clean_srcs, archive_store)
    raw_entities = sanitize_aliases(raw_entities, blueprint, corpus)
    articles = blueprint.name_articles if blueprint else ()
    titles = blueprint.name_titles if blueprint else ()
    suffixes = blueprint.name_variant_suffixes if blueprint else ()
    entities, id_map = cluster_entities(
        raw_entities, articles=articles, titles=titles, variant_suffixes=suffixes
    )
    priority = blueprint.entity_type_priority if blueprint else ()
    entities, cross_map = dedupe_cross_type(
        entities, priority,
        articles=articles, titles=titles, variant_suffixes=suffixes,
    )
    entities = sanitize_aliases(entities, blueprint, corpus)
    for key, val in id_map.items():
        id_map[key] = cross_map.get(val, val)
    all_rels = [
        Relation(
            r.source_id_entity, r.target_id_entity, r.relation_type,
            clean_arc_or_era_label(r.arc_or_context),
            clean_evolution_note(r.dynamic_or_evolution),
            [s for s in r.source_ids if s not in noisy_ids],
        )
        for b in batches for r in b.relations
        if not (noisy_ids and r.source_ids and set(r.source_ids) <= noisy_ids)
    ] + _resolve_pending(batches, entities, articles, titles)
    valid_ids = {e.id for e in entities}
    relations = [
        r for r in merge_relations(all_rels, id_map)
        if r.source_id_entity in valid_ids and r.target_id_entity in valid_ids
    ]
    entities = promote_domains(entities, relations, blueprint)
    entities.sort(key=lambda e: (-len(e.facts), e.name.casefold()))
    return KnowledgeGraph({e.id: e for e in entities}, relations, clean_srcs)
