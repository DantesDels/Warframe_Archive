"""Mermaid causal graph and JSON Canvas helpers for Domain 01 Chronology."""

from __future__ import annotations

from typing import Any

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ...graph_engine.models import Entity


def causal_mermaid(
    graph: KnowledgeGraph, events: list[Entity], blueprint: Blueprint
) -> str:
    """Render the horizontal Mermaid causal graph across all extracted events."""
    ev_ids = {e.id for e in events}
    lines = ["graph LR"]
    for e in events:
        nid = e.id.replace("-", "_")
        lbl = e.name.replace('"', "'")
        lines.append(f'    {nid}["{lbl}"]')
    for r in graph.relations:
        if r.source_id_entity in ev_ids and r.target_id_entity in ev_ids:
            lbl = blueprint.relation_label(r.relation_type).replace('"', "'")
            src = r.source_id_entity.replace("-", "_")
            dst = r.target_id_entity.replace("-", "_")
            lines.append(f"    {src} -->|{lbl}| {dst}")
    return "\n".join(lines)


def chronology_canvas(
    graph: KnowledgeGraph,
    events: list[Entity],
    blueprint: Blueprint,
    paths: dict[str, str],
) -> dict[str, Any]:
    """Build the Obsidian JSON Canvas payload for the chronological timeline."""
    ev_ids = {e.id for e in events if e.id in paths}
    nodes = [
        {
            "id": f"ev-{e.id}",
            "type": "file",
            "file": paths[e.id],
            "x": idx * 320,
            "y": 0,
            "width": 260,
            "height": 120,
        }
        for idx, e in enumerate(events)
        if e.id in ev_ids
    ]
    edges = [
        {
            "id": f"ce-{i}",
            "fromNode": f"ev-{r.source_id_entity}",
            "toNode": f"ev-{r.target_id_entity}",
            "fromSide": "right",
            "toSide": "left",
            "label": blueprint.relation_label(r.relation_type),
        }
        for i, r in enumerate(graph.relations)
        if r.source_id_entity in ev_ids and r.target_id_entity in ev_ids
    ]
    return {"nodes": nodes, "edges": edges}
