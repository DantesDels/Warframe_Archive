"""Grouping and Markdown rendering of standalone dialogue graph archives."""

from __future__ import annotations

from ...modalities.dialogue_models import DialogueGraph
from ...scraper.semantic.models import canonical_key
from .dialogue_mermaid import DialogueMermaidRenderer


def group_by_title(
    graphs: list[DialogueGraph],
) -> dict[str, list[DialogueGraph]]:
    """Group non-empty dialogue graphs by normalized source title."""
    groups: dict[str, list[DialogueGraph]] = {}
    for graph in graphs:
        if graph.conversations:
            key = canonical_key(graph.title) or graph.graph_id
            groups.setdefault(key, []).append(graph)
    return groups


def render_group_note(
    graphs: list[DialogueGraph],
    renderer: DialogueMermaidRenderer,
    max_convos: int,
) -> str:
    """Render one Mermaid note for all conversations sharing a source title."""
    title = graphs[0].title or graphs[0].graph_id
    actors = sorted({a for g in graphs for a in g.participants})
    total = sum(len(g.conversations) for g in graphs)
    lines = [
        f"# Archives de dialogues — {title}",
        "",
        f"- **Interlocuteurs identifiés** : {', '.join(actors) or title}",
        f"- **Conversations archivées** : {total}",
        "",
        "## Dialogues & Embranchements",
        "",
    ]
    rendered = 0
    for graph in graphs:
        for convo in graph.conversations:
            if rendered >= max_convos:
                break
            lines.append(renderer.render_conversation_section(convo))
            lines.append("")
            rendered += 1
    urls = sorted({g.source_url for g in graphs if g.source_url})
    if urls:
        lines.extend(["> [!cite]- Sources", *[f"> - {url}" for url in urls], ""])
    return "\n".join(lines).rstrip() + "\n"
