"""Parse and validate LLM extraction records against the blueprint contract."""

from __future__ import annotations

from typing import Any

from ..blueprint import Blueprint
from ..scraper.semantic.models import canonical_key, fold_confusables
from .documents import SourceChunk
from .entity_parsing import parse_entities, valid_source_id
from .json_salvage import decode_llm_json, strip_reasoning
from .models import Entity, ExtractedBatch, Relation, UnresolvedRelation
from .triage.pipe_parser import has_pipe_records, parse_pipe_records
from .triage.record_validators import clean_arc_or_era_label, clean_evolution_note

__all__ = ["parse_extraction", "strip_reasoning"]

_RELATION_SYNONYMS: dict[str, tuple[str, ...]] = {
    "BELONGS_TO": ("BELONGS_TO", "MEMBER_OF"),
    "MEMBER_OF": ("BELONGS_TO", "MEMBER_OF"),
    "MEMBRE_DE": ("BELONGS_TO", "MEMBER_OF"),
    "IN_FACTION": ("BELONGS_TO", "MEMBER_OF"),
    "AFFILIATED_WITH": ("BELONGS_TO", "MEMBER_OF"),
    "INVOLVES_FACTION": ("INVOLVES_FACTION", "IMPLICATES_FACTION"),
    "IMPLICATES_FACTION": ("INVOLVES_FACTION", "IMPLICATES_FACTION"),
    "IMPLIQUE_FACTION": ("INVOLVES_FACTION", "IMPLICATES_FACTION"),
    "IMPLIQUE_LA_FACTION": ("INVOLVES_FACTION", "IMPLICATES_FACTION"),
    "INVOLVES_ACTOR": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "ACTOR_IN": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "IMPLIQUE_ACTEUR": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "IMPLIQUE_L_ACTEUR": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "INVOLVES": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "PARTICIPATES_IN": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "PARTICIPATED_IN": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "FOUGHT_IN": ("INVOLVES_ACTOR", "ACTOR_IN"),
    "CAUSES": ("TRIGGERS",),
    "CAUSED": ("TRIGGERS",),
    "LED_TO": ("TRIGGERS",),
    "DECLENCHE": ("TRIGGERS",),
    "RESULT_OF": ("CONSEQUENCE_OF",),
    "CAUSED_BY": ("CONSEQUENCE_OF",),
    "FOLLOWS": ("CONSEQUENCE_OF",),
    "CONSEQUENCE_DE": ("CONSEQUENCE_OF",),
    "PRECEDE": ("PRECEDES",),
    "SUCCEDE_A": ("SUCCEEDS",),
    "SIMULTANE_A": ("SIMULTANEOUS_WITH",),
    "RULES": ("GOVERNS", "GOVERNED_BY", "LEADS"),
    "GOVERNED_BY": ("GOVERNS", "GOVERNED_BY"),
    "GOVERNS": ("GOVERNS", "LEADS"),
    "GOUVERNE": ("GOVERNS", "LEADS"),
    "COMMANDS": ("LEADS",),
    "DIRIGE": ("LEADS",),
    "CREATED": ("CREATED_BY", "RELATED_TO"),
    "CREATED_BY": ("CREATED_BY", "ORIGINATES_FROM"),
    "CREE_PAR": ("CREATED_BY", "ORIGINATES_FROM"),
    "ORIGINATES_FROM": ("CREATED_BY", "ORIGINATES_FROM"),
    "ENEMY_OF": ("OPPOSES",),
    "FIGHTS": ("OPPOSES",),
    "OPPOSE_A": ("OPPOSES",),
    "ALLY_OF": ("ALLIED_WITH",),
    "ALLIE_DE": ("ALLIED_WITH",),
    "IN_LOCATION": ("LOCATED_IN",),
    "BASED_IN": ("LOCATED_IN",),
    "SITUE_A": ("LOCATED_IN",),
    "A_EU_LIEU_A": ("OCCURRED_IN",),
    "PART_OF": ("PART_OF_ARC", "SUB_ARC_OF", "RELATED_TO"),
    "APPARTIENT_A_L_ARC": ("PART_OF_ARC",),
    "SOUS_ARC_DE": ("SUB_ARC_OF",),
    "DEFINIT": ("DEFINES",),
    "ILLUSTRE": ("EXPLAINS",),
    "LIE_A": ("RELATED_TO",),
}


def _resolve_relation_type(raw_type: Any, blueprint: Blueprint) -> str:
    cand = str(raw_type or "").strip()
    if cand in blueprint.relation_types:
        return cand
    norm = canonical_key(fold_confusables(cand)).upper().replace(" ", "_")
    if norm in blueprint.relation_types:
        return norm
    for target in _RELATION_SYNONYMS.get(norm, ()):
        if target in blueprint.relation_types:
            return target
    low = cand.casefold()
    for key, spec in blueprint.relation_types.items():
        if key.casefold() == low or spec.label.casefold() == low:
            return key
    return ""


def _relations(
    data: dict[str, Any],
    blueprint: Blueprint,
    by_key: dict[str, Entity],
    alias_map: dict[str, str],
    fallback: str,
) -> tuple[list[Relation], list[UnresolvedRelation]]:
    relations: list[Relation] = []
    unresolved: list[UnresolvedRelation] = []
    for raw in data.get("relations") or []:
        if not isinstance(raw, dict):
            continue
        relation_type = _resolve_relation_type(raw.get("type"), blueprint)
        if not relation_type:
            continue
        source_name = str(raw.get("source") or "").strip()
        target_name = str(raw.get("target") or "").strip()
        source = by_key.get(canonical_key(source_name))
        target = by_key.get(canonical_key(target_name))
        source_id = valid_source_id(raw.get("source_id"), alias_map, fallback)
        arc = clean_arc_or_era_label(str(raw.get("arc") or ""))
        evolution = clean_evolution_note(
            str(raw.get("evolution") or raw.get("evidence") or "")
        )
        if source is not None and target is not None and source.id != target.id:
            relations.append(
                Relation(
                    source_id_entity=source.id,
                    target_id_entity=target.id,
                    relation_type=relation_type,
                    arc_or_context=arc,
                    dynamic_or_evolution=evolution,
                    source_ids=[source_id],
                )
            )
        elif (
            source_name
            and target_name
            and canonical_key(source_name) != canonical_key(target_name)
        ):
            unresolved.append(
                UnresolvedRelation(
                    source_name=source_name,
                    target_name=target_name,
                    relation_type=relation_type,
                    arc_or_context=arc,
                    dynamic_or_evolution=evolution,
                    source_ids=[source_id],
                )
            )
    return relations, unresolved


def build_chunk_alias_map(chunks: list[SourceChunk]) -> dict[str, str]:
    """Map both short ``C0..Cn`` refs and full ``chunk_id`` strings to ``chunk_id``."""
    mapping: dict[str, str] = {}
    for idx, chunk in enumerate(chunks):
        mapping[f"C{idx}"] = chunk.chunk_id
        mapping[chunk.chunk_id] = chunk.chunk_id
    return mapping


def parse_extraction(
    text: str, blueprint: Blueprint, chunks: list[SourceChunk]
) -> ExtractedBatch:
    """Turn one LLM answer (pipe lines or JSON) into a validated batch."""
    chunk_ids = [chunk.chunk_id for chunk in chunks]
    alias_map = build_chunk_alias_map(chunks)
    fallback = chunk_ids[0] if chunk_ids else ""
    cleaned = strip_reasoning(text)
    data = (
        parse_pipe_records(cleaned)
        if has_pipe_records(cleaned)
        else decode_llm_json(cleaned)
    )
    by_key = parse_entities(data, blueprint, alias_map, fallback)
    relations, unresolved = _relations(data, blueprint, by_key, alias_map, fallback)
    return ExtractedBatch(
        chunk_ids=chunk_ids,
        entities=list(by_key.values()),
        relations=relations,
        unresolved_relations=unresolved,
    )
