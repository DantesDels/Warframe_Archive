"""Fallback Vault NotePlan builder for standalone DialogueGraph documents."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...modalities.retriever import RawArchiveRetriever
from ...scraper.slugs import slugify
from ..planning import NotePlan
from .dialogue_mermaid import DialogueMermaidRenderer
from .dialogue_notes import group_by_title, render_group_note


def unmatched_dialogue_plans(
    existing_plans: list[NotePlan],
    retriever: RawArchiveRetriever | None,
    blueprint: Blueprint,
    *,
    max_conversations_per_graph: int = 8,
) -> list[NotePlan]:
    """Emit dedicated Mermaid dialogue chapters for graphs unmatched by entities."""
    if retriever is None or not retriever.store.dialogue_graphs:
        return []
    matched_convo_ids: set[str] = set()
    for plan in existing_plans:
        if not plan.search_names:
            continue
        for convo in retriever.retrieve_conversations(
            plan.search_names, referenced_sources=plan.referenced_sources
        ):
            matched_convo_ids.add(convo.conversation_id)

    folder = (
        blueprint.vault.get("characters_folder")
        or blueprint.vault.get("arcs_folder")
        or "02_Histoire_et_Arcs"
    )
    used_paths = {p.relative_path for p in existing_plans}
    renderer = DialogueMermaidRenderer()
    extra_plans: list[NotePlan] = []
    groups = group_by_title(retriever.store.dialogue_graphs)
    for graphs in groups.values():
        if any(c.conversation_id in matched_convo_ids for g in graphs
               for c in g.conversations):
            continue
        title = graphs[0].title or graphs[0].graph_id
        slug = slugify(title) or graphs[0].graph_id
        rel_path = f"{folder}/dialogues-{slug}.md"
        idx = 2
        while rel_path in used_paths:
            rel_path = f"{folder}/dialogues-{slug}-{idx}.md"
            idx += 1
        used_paths.add(rel_path)
        body = render_group_note(graphs, renderer, max_conversations_per_graph)
        payload = {
            "dialogue_graph_ids": [g.graph_id for g in graphs],
            "title": title,
            "conversations": [
                c.conversation_id
                for g in graphs
                for c in g.conversations[:max_conversations_per_graph]
            ],
        }
        fields = {
            "id": f"dialogue-{graphs[0].graph_id}",
            "type": "dialogue_graph",
            "aliases": [title] if title else [],
            "tags": ["dialogue_graph"],
            "sources_count": sum(
                1 for g in graphs if (g.source_url or g.source_id)
            ),
        }
        extra_plans.append(
            NotePlan(
                relative_path=rel_path,
                payload=payload,
                body=body,
                fields=fields,
                self_name=title,
                entity_type="character",
            )
        )
    return extra_plans

