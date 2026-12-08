"""Fallback Vault NotePlan builder for standalone DialogueGraph documents."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...modalities.dialogue_models import DialogueGraph
from ...modalities.retriever import RawArchiveRetriever
from ...scraper.slugs import slugify
from ..planning import NotePlan
from .dialogue_mermaid import DialogueMermaidRenderer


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
    for dgraph in retriever.store.dialogue_graphs:
        if not dgraph.conversations:
            continue
        if any(c.conversation_id in matched_convo_ids for c in dgraph.conversations):
            continue
        slug = slugify(dgraph.title) or dgraph.graph_id
        rel_path = f"{folder}/dialogues-{slug}.md"
        idx = 2
        while rel_path in used_paths:
            rel_path = f"{folder}/dialogues-{slug}-{idx}.md"
            idx += 1
        used_paths.add(rel_path)
        body = _render_standalone_dialogue_note(
            dgraph, renderer, max_conversations_per_graph
        )
        payload = {
            "dialogue_graph_id": dgraph.graph_id,
            "title": dgraph.title,
            "conversations": [
                c.conversation_id
                for c in dgraph.conversations[:max_conversations_per_graph]
            ],
        }
        fields = {
            "id": f"dialogue-{dgraph.graph_id}",
            "type": "dialogue_graph",
            "aliases": [dgraph.title] if dgraph.title else [],
            "tags": ["dialogue_graph"],
            "sources_count": 1 if (dgraph.source_url or dgraph.source_id) else 0,
        }
        extra_plans.append(
            NotePlan(
                relative_path=rel_path,
                payload=payload,
                body=body,
                fields=fields,
                self_name=dgraph.title,
                entity_type="character",
            )
        )
    return extra_plans


def _render_standalone_dialogue_note(
    dgraph: DialogueGraph,
    renderer: DialogueMermaidRenderer,
    max_convos: int,
) -> str:
    title = dgraph.title or dgraph.graph_id
    actors = ", ".join(dgraph.participants) or title
    lines = [
        f"# Archives de dialogues — {title}",
        "",
        f"- **Interlocuteurs identifiés** : {actors}",
        f"- **Conversations archivées** : {len(dgraph.conversations)}",
        "",
        "## Dialogues & Embranchements",
        "",
    ]
    for convo in dgraph.conversations[:max_convos]:
        lines.append(renderer.render_conversation_section(convo))
        lines.append("")
    if dgraph.source_url:
        lines.extend(["> [!cite]- Sources", f"> - {dgraph.source_url}", ""])
    return "\n".join(lines).rstrip() + "\n"
