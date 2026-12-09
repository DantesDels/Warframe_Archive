"""Domain 04 â€” Factions and organizations notes."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ..citations import sources_callout
from ..mermaid import entity_mermaid
from .llm_writer import NARRATIVE_TOKEN


def render_faction_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> str:
    """Render a faction note with ideology, inter-faction relations and members."""
    fac = graph.entities[entity_id]
    micro = blueprint.sections.get("micro", {})
    fsec = blueprint.sections.get("faction", {})
    members, inter = faction_links(graph, entity_id, blueprint)
    lines = [
        f"# {fac.name}",
        "",
        f"## {micro.get('narrative', 'SynthÃ¨se encyclopÃ©dique')}",
        "",
        NARRATIVE_TOKEN,
        "",
        f"## {fsec.get('ideology', 'IdÃ©ologie, philosophie et objectifs')}",
        "",
        f"- **IdÃ©ologie** : {fac.attributes.get('ideology') or 'â€”'}",
        f"- **Philosophie** : {fac.attributes.get('philosophy') or 'â€”'}",
        f"- **Objectifs** : {fac.attributes.get('objectives') or 'â€”'}",
        "",
        f"## {fsec.get('members', 'Membres connus')}",
        "",
        *(members or ["- *(Aucun membre rattachÃ©.)*"]),
        "",
        f"## {fsec.get('inter_factions', 'Relations inter-factions')}",
        "",
        *(inter or ["- *(Aucune relation inter-factions recensÃ©e.)*"]),
        "",
        f"## {micro.get('facts', 'Faits Ã©tablis')}",
        "",
        *[f"- {f.statement} â€” source `{f.source_id}`" for f in fac.facts],
        "",
        "```mermaid",
        entity_mermaid(graph, entity_id, blueprint),
        "```",
        "",
    ]
    sids = [f.source_id for f in fac.facts] + [
        s for r in graph.neighbors(entity_id) for s in r.source_ids
    ]
    lines += sources_callout(sids, graph.sources, micro.get("sources", "Sources"))
    return "\n".join(lines) + "\n"


def faction_links(
    graph: KnowledgeGraph, eid: str, blueprint: Blueprint
) -> tuple[list[str], list[str]]:
    members: list[str] = []
    inter: list[str] = []
    for r in graph.neighbors(eid):
        out = r.source_id_entity == eid
        oid = r.target_id_entity if out else r.source_id_entity
        other = graph.entities.get(oid)
        if other is None:
            continue
        is_member = other.entity_type == "character" and r.relation_type in {
            "BELONGS_TO",
            "LEADS",
        }
        if is_member:
            role = "Dirigeant" if r.relation_type == "LEADS" else "Membre"
            entry = f"- [[{other.name}]] ({role})"
            if entry not in members:
                members.append(entry)
        elif other.entity_type in {"faction", "polity"}:
            lbl = blueprint.relation_label(r.relation_type)
            evol = f" â€” {r.dynamic_or_evolution}" if r.dynamic_or_evolution else ""
            inter.append(f"- [[{other.name}]] : {lbl}{evol}")
    return members, inter
