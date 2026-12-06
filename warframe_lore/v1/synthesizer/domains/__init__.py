"""Domain renderer dispatch and guaranteed 7+1 encyclopedic folder planning."""

from __future__ import annotations

from typing import Any

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ..notes_micro import render_entity_note as render_generic_entity_note
from .characters import render_character_note
from .chronology import chronology_plans, render_event_note
from .concepts import render_arc_entity_note, render_concept_note
from .factions import render_faction_note
from .lexicon import lexicon_glossary_plan, render_lexicon_note
from .llm_writer import (
    NARRATIVE_TOKEN,
    build_narrative_context,
    inject_llm_narrative,
    prefetch_batched_narratives,
)
from .politics import politics_overview_plan, render_polity_note

__all__ = [
    "NARRATIVE_TOKEN",
    "build_narrative_context",
    "chronology_plans",
    "inject_llm_narrative",
    "is_encyclopedic_blueprint",
    "lexicon_glossary_plan",
    "politics_overview_plan",
    "prefetch_batched_narratives",
    "render_domain_entity_note",
]

_DOMAIN_RENDERERS = {
    "event": render_event_note,
    "arc": render_arc_entity_note,
    "character": render_character_note,
    "faction": render_faction_note,
    "polity": render_polity_note,
    "concept": render_concept_note,
    "lexicon": render_lexicon_note,
}


def is_encyclopedic_blueprint(blueprint: Blueprint) -> bool:
    """Return True when ``blueprint`` declares the 7-domain encyclopedic vault."""
    return "chronology_folder" in blueprint.vault


def render_domain_entity_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> tuple[str, dict[str, Any] | None]:
    """Render an entity note using its specialized domain renderer when active."""
    entity = graph.entities[entity_id]
    if not is_encyclopedic_blueprint(blueprint):
        return render_generic_entity_note(graph, entity_id, blueprint), None
    renderer = _DOMAIN_RENDERERS.get(entity.entity_type, render_generic_entity_note)
    body = renderer(graph, entity_id, blueprint)
    type_label = blueprint.entity_types[entity.entity_type].label
    ctx = build_narrative_context(
        entity.name,
        type_label,
        [f.statement for f in entity.facts],
        entity.attributes,
    )
    return body, ctx
