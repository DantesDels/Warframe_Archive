"""Domain 03 — Characters: biography, psychology, actions and relational table."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ...graph_engine.models import Entity, Relation
from ..citations import sources_callout
from ..mermaid import entity_mermaid, resolved_neighbors
from .llm_writer import NARRATIVE_TOKEN


def render_character_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> str:
    """Render an exhaustive character encyclopedia note."""
    ch = graph.entities[entity_id]
    micro = blueprint.sections.get("micro", {})
    csec = blueprint.sections.get("character", {})
    lines = [f"# {ch.name}", "", f"## {micro.get('identity', 'Identité')}", ""]
    lines.append(f"- **Type** : {blueprint.entity_types[ch.entity_type].label}")
    if ch.aliases:
        lines.append(f"- **Alias** : {', '.join(ch.aliases)}")
    for k in ("status", "role", "origin"):
        if val := ch.attributes.get(k):
            lines.append(f"- **{k.capitalize()}** : {val}")
    lines += [
        "", f"## {csec.get('history', 'Histoire complète')}", "",
        NARRATIVE_TOKEN, "",
    ]
    for f in ch.facts:
        arc = f" *({f.arc_or_context})*" if f.arc_or_context else ""
        lines.append(f"- {f.statement}{arc} — source `{f.source_id}`")
    lines += [
        "", f"## {csec.get('psychology', 'Psychologie, motivations et évolution')}", "",
        f"- **Psychologie** : {ch.attributes.get('psychology') or 'Non spécifiée'}",
        f"- **Motivations** : {ch.attributes.get('motivations') or 'Non spécifiées'}",
        f"- **Évolution** : {ch.attributes.get('evolution') or _evolutions(graph, ch)}",
        "", f"## {csec.get('actions', 'Actions majeures et mineures')}", "",
    ]
    lines.extend(_action_lines(graph, ch))
    lines += [
        "", f"## {csec.get('who_is_who', 'Qui est qui (tableau relationnel)')}", "",
        "| Entité | Qui est-ce par rapport à ce personnage | Évolution | Arcs |",
        "|---|---|---|---|",
    ]
    relations = resolved_neighbors(graph, entity_id)
    for rel in relations:
        lines.append(_who_row(graph, ch, rel, blueprint))
    lines += ["", "```mermaid", entity_mermaid(graph, entity_id, blueprint), "```", ""]
    sids = [f.source_id for f in ch.facts] + [
        s for r in relations for s in r.source_ids
    ]
    lines += sources_callout(sids, graph.sources, micro.get("sources", "Sources"))
    return "\n".join(lines) + "\n"


def _evolutions(graph: KnowledgeGraph, ch: Entity) -> str:
    ev = [
        r.dynamic_or_evolution for r in resolved_neighbors(graph, ch.id)
        if r.dynamic_or_evolution
    ]
    return " ; ".join(dict.fromkeys(ev)) or "Évolution retracée dans les faits."


def _action_lines(graph: KnowledgeGraph, ch: Entity) -> list[str]:
    out: list[str] = []
    for label, key in (("Majeure", "major_actions"), ("Mineure", "minor_actions")):
        raw = ch.attributes.get(key)
        items = raw if isinstance(raw, list) else ([raw] if raw else [])
        for item in items:
            if str(item).strip():
                out.append(f"- **[{label}]** {item}")
    for rel in resolved_neighbors(graph, ch.id):
        oid = (
            rel.target_id_entity
            if rel.source_id_entity == ch.id
            else rel.source_id_entity
        )
        other = graph.entities.get(oid)
        if other and other.entity_type == "event":
            out.append(f"- **[Événement]** Impliqué dans [[{other.name}]]")
    return out or ["- *(Voir les faits établis ci-dessus.)*"]


def _who_row(
    graph: KnowledgeGraph, ch: Entity, rel: Relation, blueprint: Blueprint
) -> str:
    outgoing = rel.source_id_entity == ch.id
    other_id = rel.target_id_entity if outgoing else rel.source_id_entity
    other = graph.entities[other_id]
    label = blueprint.relation_label(rel.relation_type)
    role = (
        f"{ch.name} {label} {other.name}"
        if outgoing
        else f"{other.name} {label} {ch.name}"
    )
    evol = rel.dynamic_or_evolution or "—"
    arc = rel.arc_or_context or "—"
    return f"| [[{other.name}]] | {role} | {evol} | {arc} |"
