"""Parse and validate LLM extraction JSON against the blueprint contract."""

from __future__ import annotations

from typing import Any

from ..blueprint import Blueprint
from ..scraper.semantic.models import canonical_key
from .documents import SourceChunk
from .entity_parsing import parse_entities, valid_source_id
from .json_salvage import decode_llm_json, strip_reasoning
from .models import Entity, ExtractedBatch, Relation, UnresolvedRelation
from .triage.pipe_parser import has_pipe_records, parse_pipe_records

__all__ = ["parse_extraction", "strip_reasoning"]


_RELATION_SYNONYMS: dict[str, str] = {
    "BELONGS_TO": "MEMBER_OF",
    "IN_FACTION": "MEMBER_OF",
    "AFFILIATED_WITH": "MEMBER_OF",
    "INVOLVES_FACTION": "IMPLICATES_FACTION",
    "INVOLVES": "ACTOR_IN",
    "PARTICIPATES_IN": "ACTOR_IN",
    "FOUGHT_IN": "ACTOR_IN",
    "CAUSES": "TRIGGERS",
    "LED_TO": "TRIGGERS",
    "RESULT_OF": "CONSEQUENCE_OF",
    "FOLLOWS": "CONSEQUENCE_OF",
    "RULES": "GOVERNED_BY",
    "GOVERNS": "LEADS",
    "COMMANDS": "LEADS",
    "CREATED": "RELATED_TO",
    "CREATED_BY": "ORIGINATES_FROM",
    "ENEMY_OF": "OPPOSES",
    "FIGHTS": "OPPOSES",
    "ALLY_OF": "ALLIED_WITH",
    "IN_LOCATION": "LOCATED_IN",
    "BASED_IN": "LOCATED_IN",
}


def _resolve_relation_type(raw_type: Any, blueprint: Blueprint) -> str:
    cand = str(raw_type or "").strip()
    if cand in blueprint.relation_types:
        return cand
    norm = cand.upper().replace(" ", "_").replace("-", "_")
    if norm in blueprint.relation_types:
        return norm
    mapped = _RELATION_SYNONYMS.get(norm)
    if mapped and mapped in blueprint.relation_types:
        return mapped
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
        arc = str(raw.get("arc") or "").strip()
        evolution = str(raw.get("evolution") or raw.get("evidence") or "").strip()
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
        elif source_name and target_name and source_name != target_name:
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
