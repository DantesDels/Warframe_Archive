"""Domain 01 — Chronology: event notes, timeline index, Mermaid and canvas."""

from __future__ import annotations

import json
from typing import Any

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ...graph_engine.models import Entity
from ..citations import sources_callout
from ..mermaid import entity_mermaid
from .chronology_order import event_links, sort_events_chronologically
from .llm_writer import NARRATIVE_TOKEN


def render_event_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> str:
    """Render an atomic event note with causal neighbors, actors and factions."""
    ev = graph.entities[entity_id]
    sec = blueprint.sections.get("chronology", {})
    micro = blueprint.sections.get("micro", {})
    era = str(ev.attributes.get("era") or "Non datée")
    date = str(ev.attributes.get("date") or "—")
    causes, effects, parallel, actors, factions = event_links(graph, entity_id)
    lines = [
        f"# {ev.name}", "", f"- **Ère** : {era}  |  **Date / Repère** : {date}", "",
        f"## {micro.get('narrative', 'Synthèse encyclopédique')}", "", NARRATIVE_TOKEN,
        "", f"## {sec.get('causal_links', 'Chaîne de causalité et simultanéité')}", "",
        f"- **Causes** : {', '.join(causes) or '—'}",
        f"- **Conséquences** : {', '.join(effects) or '—'}",
        f"- **Événements simultanés** : {', '.join(parallel) or '—'}", "",
        f"## {sec.get('actors', 'Acteurs et factions impliqués')}", "",
        f"- **Personnages acteurs** : {', '.join(actors) or '—'}",
        f"- **Factions impliquées** : {', '.join(factions) or '—'}", "",
        f"## {micro.get('facts', 'Faits établis')}", "",
        *[f"- {f.statement} — source `{f.source_id}`" for f in ev.facts],
        "", "```mermaid", entity_mermaid(graph, entity_id, blueprint), "```", "",
    ]
    sids = [f.source_id for f in ev.facts] + [
        s for r in graph.neighbors(entity_id) for s in r.source_ids
    ]
    lines += sources_callout(sids, graph.sources, micro.get("sources", "Sources"))
    return "\n".join(lines) + "\n"


def chronology_plans(
    graph: KnowledgeGraph, blueprint: Blueprint, entity_paths: dict[str, str]
) -> list[tuple[str, dict[str, Any], str, dict[str, Any], bool]]:
    """Build ``01_Chronologie/_Index.md`` and ``chronologie.canvas`` tuples."""
    folder = blueprint.vault.get("chronology_folder", "01_Chronologie")
    events = sort_events_chronologically(graph)
    canvas_rel = f"{folder}/chronologie.canvas"
    canvas_data = _chronology_canvas(graph, events, blueprint, entity_paths)
    sec = blueprint.sections.get("chronology", {})
    lines = [
        f"# {sec.get('title', 'Frise chronologique des événements')}", "",
        f"![[{canvas_rel}]]", "", f"## {sec.get('eras', 'Ères et ordre causal')}", "",
    ]
    for idx, ev in enumerate(events, 1):
        era = str(ev.attributes.get("era") or ev.attributes.get("date") or "Ère")
        _, _, _, actors, factions = event_links(graph, ev.id)
        who = ", ".join([*actors, *factions]) or "—"
        lines.append(f"{idx}. **[{era}]** [[{ev.name}]] — Impliqués : {who}")
    if not events:
        lines.append("- *(Aucun événement extrait dans ce corpus.)*")
    lines += [
        "", "## Diagramme causal", "",
        "```mermaid", _causal_mermaid(graph, events, blueprint), "```", "",
    ]
    idx_payload = {"events": [e.to_dict() for e in events], "canvas": canvas_rel}
    fields = {
        "id": "index-chronologie", "type": "chronology", "aliases": [],
        "tags": ["chronology", "index"], "sources_count": len(events),
    }
    canvas_txt = json.dumps(canvas_data, ensure_ascii=False, indent=2) + "\n"
    return [
        (canvas_rel, canvas_data, canvas_txt, {}, False),
        (f"{folder}/_Index.md", idx_payload, "\n".join(lines), fields, False),
    ]


def _causal_mermaid(
    graph: KnowledgeGraph, events: list[Entity], blueprint: Blueprint
) -> str:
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


def _chronology_canvas(
    graph: KnowledgeGraph, events: list[Entity],
    blueprint: Blueprint, paths: dict[str, str],
) -> dict[str, Any]:
    ev_ids = {e.id for e in events if e.id in paths}
    nodes = [
        {"id": f"ev-{e.id}", "type": "file", "file": paths[e.id],
         "x": idx * 320, "y": 0, "width": 260, "height": 120}
        for idx, e in enumerate(events) if e.id in ev_ids
    ]
    edges = [
        {"id": f"ce-{i}", "fromNode": f"ev-{r.source_id_entity}",
         "toNode": f"ev-{r.target_id_entity}", "fromSide": "right", "toSide": "left",
         "label": blueprint.relation_label(r.relation_type)}
        for i, r in enumerate(graph.relations)
        if r.source_id_entity in ev_ids and r.target_id_entity in ev_ids
    ]
    return {"nodes": nodes, "edges": edges}
