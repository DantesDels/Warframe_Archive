"""Domains 02 & 06 — Narrative Arc entity notes and Concept notes."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ..citations import sources_callout
from ..mermaid import entity_mermaid
from .llm_writer import NARRATIVE_TOKEN


def render_arc_entity_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> str:
    """Render an explicit narrative arc / sub-arc / happening note."""
    arc = graph.entities[entity_id]
    micro = blueprint.sections.get("micro", {})
    kind = str(arc.attributes.get("arc_kind") or "Arc narratif")
    sub_arcs: list[str] = []
    events: list[str] = []
    actors: list[str] = []
    for r in graph.neighbors(entity_id):
        out = r.source_id_entity == entity_id
        other = graph.entities.get(r.target_id_entity if out else r.source_id_entity)
        if other is None:
            continue
        if r.relation_type == "SUB_ARC_OF" and not out:
            sub_arcs.append(f"- [[{other.name}]]")
        elif other.entity_type == "event":
            events.append(f"- [[{other.name}]]")
        elif other.entity_type in {"character", "faction"}:
            actors.append(f"- [[{other.name}]]")
    lines = [
        f"# {arc.name}",
        "",
        f"- **Catégorie d'arc** : {kind}",
        "",
        f"## {micro.get('narrative', 'Synthèse encyclopédique')}",
        "",
        NARRATIVE_TOKEN,
        "",
        "## Sous-arcs rattachés",
        "",
        *(sub_arcs or ["- —"]),
        "",
        "## Événements de l'arc",
        "",
        *(events or ["- —"]),
        "",
        "## Acteurs et factions",
        "",
        *(actors or ["- —"]),
        "",
        f"## {micro.get('facts', 'Faits établis')}",
        "",
        *[f"- {f.statement} — source `{f.source_id}`" for f in arc.facts],
        "",
        "```mermaid",
        entity_mermaid(graph, entity_id, blueprint),
        "```",
        "",
    ]
    sids = [f.source_id for f in arc.facts] + [
        s for r in graph.neighbors(entity_id) for s in r.source_ids
    ]
    lines += sources_callout(sids, graph.sources, micro.get("sources", "Sources"))
    return "\n".join(lines) + "\n"


def render_concept_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> str:
    """Render a real or fictional concept note with its narrative role."""
    con = graph.entities[entity_id]
    micro = blueprint.sections.get("micro", {})
    csec = blueprint.sections.get("concept", {})
    status = str(con.attributes.get("reality_status") or "Fictif / Univers")
    cat = str(con.attributes.get("category") or "Concept")
    role = str(
        con.attributes.get("narrative_role")
        or "Structurant dans les faits ci-dessous."
    )
    lines = [
        f"# {con.name}",
        "",
        f"- **Domaine** : {cat}  |  **Nature** : {status}",
        "",
        f"## {csec.get('explanation', 'Nature, mécanismes et portée')}",
        "",
        NARRATIVE_TOKEN,
        "",
        f"## {csec.get('role', 'Rôle dans le récit')}",
        "",
        role,
        "",
        f"## {micro.get('facts', 'Faits établis')}",
        "",
        *[f"- {f.statement} — source `{f.source_id}`" for f in con.facts],
        "",
        "```mermaid",
        entity_mermaid(graph, entity_id, blueprint),
        "```",
        "",
    ]
    sids = [f.source_id for f in con.facts] + [
        s for r in graph.neighbors(entity_id) for s in r.source_ids
    ]
    lines += sources_callout(sids, graph.sources, micro.get("sources", "Sources"))
    return "\n".join(lines) + "\n"
