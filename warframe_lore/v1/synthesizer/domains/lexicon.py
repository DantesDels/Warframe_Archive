"""Domain 07 — Lexicon term notes and exhaustive A-Z alphabetical glossary."""

from __future__ import annotations

from typing import Any

from ...blueprint import Blueprint
from ...graph_engine.graph import KnowledgeGraph
from ..citations import sources_callout


def render_lexicon_note(
    graph: KnowledgeGraph, entity_id: str, blueprint: Blueprint
) -> str:
    """Render an atomic lexicon term note with cross-domain wikilinks."""
    term = graph.entities[entity_id]
    micro = blueprint.sections.get("micro", {})
    lsec = blueprint.sections.get("lexicon", {})
    defn = str(
        term.attributes.get("definition")
        or (term.facts[0].statement if term.facts else "Terme propre à l'univers.")
    )
    ctx = str(
        term.attributes.get("usage_context") or "Usage général dans le corpus."
    )
    linked: list[str] = []
    for r in graph.neighbors(entity_id):
        oid = (
            r.target_id_entity
            if r.source_id_entity == entity_id
            else r.source_id_entity
        )
        if oid in graph.entities:
            linked.append(f"[[{graph.entities[oid].name}]]")
    lines = [
        f"# {term.name}",
        "",
        f"## {lsec.get('definition', 'Définition')}",
        "",
        defn,
        "",
        f"## {lsec.get('context', 'Contexte et renvois')}",
        "",
        f"- **Contexte d'utilisation** : {ctx}",
        f"- **Renvois** : {', '.join(dict.fromkeys(linked)) or '—'}",
        "",
        *[f"- {f.statement} — source `{f.source_id}`" for f in term.facts],
        "",
    ]
    sids = [f.source_id for f in term.facts] + [
        s for r in graph.neighbors(entity_id) for s in r.source_ids
    ]
    lines += sources_callout(sids, graph.sources, micro.get("sources", "Sources"))
    return "\n".join(lines) + "\n"


def lexicon_glossary_plan(
    graph: KnowledgeGraph, blueprint: Blueprint, entity_paths: dict[str, str]
) -> tuple[str, dict[str, Any], str, dict[str, Any]]:
    """Build ``07_Lexique/_Index.md`` as an exhaustive alphabetical A-Z glossary."""
    folder = blueprint.vault.get("lexicon_folder", "07_Lexique")
    lsec = blueprint.sections.get("lexicon", {})
    terms = sorted(
        (e for e in graph.entities.values() if e.entity_type == "lexicon"),
        key=lambda e: e.name.casefold(),
    )
    lines = [f"# {lsec.get('title', 'Lexique complet de l’Univers')}", ""]
    current_letter = ""
    for t in terms:
        letter = t.name[:1].upper() or "#"
        if letter != current_letter:
            current_letter = letter
            lines += [f"## {current_letter}", ""]
        defn = str(
            t.attributes.get("definition")
            or (t.facts[0].statement if t.facts else "")
        )
        path = entity_paths.get(t.id, t.name)
        lines.append(f"- **[[{path}|{t.name}]]** : {defn}")
    if not terms:
        lines.append("- *(Aucun terme lexical extrait dans ce corpus.)*")
    lines.append("")
    payload = {"terms": [t.to_dict() for t in terms]}
    fields = {
        "id": "index-lexique",
        "type": "lexicon",
        "aliases": [],
        "tags": ["lexicon", "index"],
        "sources_count": len(terms),
    }
    return f"{folder}/_Index.md", payload, "\n".join(lines), fields
