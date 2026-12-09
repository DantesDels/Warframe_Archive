"""Domain 05 — Political systems notes and global political overview."""

from __future__ import annotations

from typing import Any

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ..citations import sources_callout
from ..mermaid import entity_mermaid
from .factions import faction_links
from .llm_writer import NARRATIVE_TOKEN


def render_polity_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> str:
    """Render a political regime / polity note from origins to current state."""
    pol = graph.entities[entity_id]
    micro = blueprint.sections.get("micro", {})
    fsec = blueprint.sections.get("faction", {})
    members, inter = faction_links(graph, entity_id, blueprint)
    lines = [
        f"# {pol.name}",
        "",
        f"- **Régime** : {pol.attributes.get('regime_type') or 'Système politique'}",
        f"- **Idéologie** : {pol.attributes.get('ideology') or '—'}",
        f"- **Origines** : {pol.attributes.get('origins') or '—'}",
        f"- **État actuel** : {pol.attributes.get('current_state') or '—'}",
        f"- **Équilibre de pouvoir** : {pol.attributes.get('power_balance') or '—'}",
        "",
        f"## {micro.get('narrative', 'Synthèse encyclopédique')}",
        "",
        NARRATIVE_TOKEN,
        "",
        f"## {fsec.get('members', 'Membres connus')}",
        "",
        *(members or ["- *(Aucun membre rattaché.)*"]),
        "",
        f"## {fsec.get('inter_factions', 'Relations inter-factions')}",
        "",
        *(inter or ["- *(Aucune relation inter-factions recensée.)*"]),
        "",
        f"## {micro.get('facts', 'Faits établis')}",
        "",
        *[f"- {f.statement} — source `{f.source_id}`" for f in pol.facts],
        "",
        "```mermaid",
        entity_mermaid(graph, entity_id, blueprint),
        "```",
        "",
    ]
    sids = [f.source_id for f in pol.facts] + [
        s for r in graph.neighbors(entity_id) for s in r.source_ids
    ]
    lines += sources_callout(sids, graph.sources, micro.get("sources", "Sources"))
    return "\n".join(lines) + "\n"


def politics_overview_plan(
    graph: KnowledgeGraph, blueprint: Blueprint
) -> tuple[str, dict[str, Any], str, dict[str, Any]]:
    """Build ``05_Systeme_Politique/00_Situation_Politique.md``."""
    folder = blueprint.vault.get("politics_folder", "05_Systeme_Politique")
    psec = blueprint.sections.get("politics", {})
    polities = [e for e in graph.entities.values() if e.entity_type == "polity"]
    factions = [e for e in graph.entities.values() if e.entity_type == "faction"]
    conflicts = [
        f"- [[{graph.entities[r.source_id_entity].name}]] "
        f"{blueprint.relation_label(r.relation_type)} "
        f"[[{graph.entities[r.target_id_entity].name}]]"
        + (f" *({r.dynamic_or_evolution})*" if r.dynamic_or_evolution else "")
        for r in graph.relations
        if r.relation_type in {"OPPOSES", "ALLIED_WITH", "GOVERNS", "SUCCEEDS"}
        and r.source_id_entity in graph.entities
        and r.target_id_entity in graph.entities
    ]
    active_factions = ", ".join(f"[[{f.name}]]" for f in factions) or "—"
    regime_lines = [
        f"- [[{p.name}]] — Origines : {p.attributes.get('origins') or '—'} "
        f"| État actuel : {p.attributes.get('current_state') or '—'}"
        for p in polities
    ] or [f"- Factions actives : {active_factions}"]
    lines = [
        f"# {psec.get('title', 'Situation politique et évolution')}",
        "",
        f"## {psec.get('regimes', 'Régimes et gouvernance')}",
        "",
        *regime_lines,
        "",
        f"## {psec.get('power_balance', 'Équilibres de pouvoir et conflits')}",
        "",
        *(conflicts or ["- *(Aucun conflit ou transition géopolitique recensé.)*"]),
        "",
    ]
    payload = {
        "polities": [p.to_dict() for p in polities],
        "conflicts": conflicts,
    }
    fields = {
        "id": "politics-overview",
        "type": "politics",
        "aliases": [],
        "tags": ["politics", "overview"],
        "sources_count": len(polities),
    }
    return f"{folder}/00_Situation_Politique.md", payload, "\n".join(lines), fields
