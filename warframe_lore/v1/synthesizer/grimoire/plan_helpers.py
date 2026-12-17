"""Path resolution and chunk-provenance helpers for Vault NotePlan building."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...graph_engine.graph import Community, KnowledgeGraph
from ...graph_engine.guards.name_keys import has_variant_suffix
from ...graph_engine.triage.record_validators import clean_arc_or_era_label
from ...scraper.semantic.models import canonical_key
from ...scraper.slugs import slugify


def refs_for_chunks(graph: KnowledgeGraph, chunk_ids: set[str]) -> set[str]:
    """Collect document IDs, chunk IDs and URLs referenced by ``chunk_ids``."""
    refs: set[str] = set()
    for cid in chunk_ids:
        if not cid:
            continue
        doc_id = cid.split("::", 1)[0]
        refs.update((cid, doc_id))
        if (src := graph.sources.get(cid)) is not None:
            if src.url:
                refs.add(src.url)
            if src.source_id and ("::" not in cid or src.source_id == doc_id):
                refs.add(src.source_id)
    return refs


def _is_empty_entity(graph: KnowledgeGraph, entity_id: str) -> bool:
    """True when an entity has no fact and no source, hence no chapter to write."""
    entity = graph.entities[entity_id]
    if entity.facts:
        return False
    return not any(
        source_id in graph.sources
        for relation in graph.neighbors(entity_id)
        for source_id in relation.source_ids
    )


def resolve_entity_paths(graph: KnowledgeGraph, blueprint: Blueprint) -> dict[str, str]:
    """Assign unique relative Vault paths to every sourced entity in ``graph``."""
    paths: dict[str, str] = {}
    used: set[str] = set()
    for eid, ent in graph.entities.items():
        if ent.entity_type == "arc" and not clean_arc_or_era_label(ent.name):
            continue
        if _is_empty_entity(graph, eid):
            continue
        folder = blueprint.folder_for(ent.entity_type)
        path = f"{folder}/{slugify(ent.name) or eid}.md"
        if path in used:
            path = f"{folder}/{slugify(ent.name)}-{eid[-6:]}.md"
        used.add(path)
        paths[eid] = path
    return paths


def _is_valid_arc_community(
    graph: KnowledgeGraph, comm: Community, blueprint: Blueprint
) -> bool:
    label = clean_arc_or_era_label(comm.label)
    if len(comm.entity_ids) < 2 or not label:
        return False
    if not any(graph.neighbors(eid) for eid in comm.entity_ids):
        return False
    if has_variant_suffix(label, blueprint.name_variant_suffixes):
        return False
    for tid in ("arc", "event"):
        spec = blueprint.entity_types.get(tid)
        if spec and (spec.should_drop(label) or spec.is_excluded(label)):
            return False
    char_spec = blueprint.entity_types.get("character")
    if char_spec and char_spec.is_excluded(label):
        return False
    members = [graph.entities[e] for e in comm.entity_ids if e in graph.entities]
    member_ids = {m.id for m in members}
    attested = {
        canonical_key(a)
        for m in members
        for a in (
            *(f.arc_or_context for f in m.facts),
            str(m.attributes.get("era") or ""),
        )
        if clean_arc_or_era_label(a)
    } | {
        canonical_key(r.arc_or_context)
        for r in graph.relations
        if r.source_id_entity in member_ids
        and r.target_id_entity in member_ids
        and clean_arc_or_era_label(r.arc_or_context)
    }
    lkey = canonical_key(label)
    if lkey in attested:
        return True
    if all(m.entity_type in {"concept", "lexicon"} for m in members):
        return False
    non_arc_keys = {
        canonical_key(e.name)
        for e in graph.entities.values()
        if e.entity_type in {"concept", "lexicon"}
    }
    return lkey not in non_arc_keys


def resolve_community_paths(
    graph: KnowledgeGraph, blueprint: Blueprint
) -> dict[int, tuple[str, str]]:
    """Assign Vault paths to connected narrative communities without promo noise."""
    folder = blueprint.vault["arcs_folder"]
    paths: dict[int, tuple[str, str]] = {}
    used: set[str] = set()
    for comm in graph.analysis.communities if graph.analysis else []:
        if not _is_valid_arc_community(graph, comm, blueprint):
            continue
        slug = slugify(comm.label) or str(comm.id)
        stem = f"{folder}/arc-{slug}"
        if stem in used:
            stem = f"{folder}/arc-{comm.id}-{slug}"
        used.add(stem)
        paths[comm.id] = (f"{stem}.md", f"{stem}.canvas")
    return paths
