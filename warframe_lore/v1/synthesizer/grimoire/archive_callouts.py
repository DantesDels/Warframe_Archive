"""Deterministic injection of verbatim primary archives, media and dialogue trees."""

from __future__ import annotations

from collections.abc import Collection

from ...modalities.archive_store import RawArchiveEntry
from ...modalities.dialogue_models import DialogueConversation
from ...modalities.retriever import RawArchiveRetriever
from ...scraper.collect.wikitext.sanitize import (
    sanitize_wikitext,
    strip_non_narrative_sections,
)
from ..manifest import content_hash
from .dialogue_mermaid import DialogueMermaidRenderer


def render_enrichment_blocks(
    names: list[str],
    retriever: RawArchiveRetriever | None,
    *,
    referenced_sources: Collection[str] | None = None,
    max_archives: int = 3,
    max_conversations: int = 4,
) -> str:
    """Build strictly scoped codex/media callouts and DialogueMermaid blocks."""
    if retriever is None or not names:
        return ""
    canonical = names[:1]
    sections: list[str] = []
    primaries = retriever.retrieve_entries(
        canonical,
        modalities=("primary_archive",),
        top_k=max_archives,
        referenced_sources=referenced_sources,
        require_subject_match=True,
    )
    if primaries:
        blocks = [b for e in primaries if (b := _format_callout("cite", e))]
        if blocks:
            sections.extend(["## Archives primaires & Codex (verbatim)", ""])
            for block in blocks:
                sections.extend([block, ""])

    medias = retriever.retrieve_entries(
        canonical,
        modalities=("media_feed",),
        top_k=2,
        canonical_title_only=True,
    )
    if medias:
        sections.extend(["## Dossiers & Médias officiels", ""])
        for entry in medias:
            sections.extend([_format_callout("info", entry, max_chars=2_400), ""])

    convos: list[DialogueConversation] = retriever.retrieve_conversations(
        canonical,
        max_conversations=max_conversations,
        referenced_sources=referenced_sources,
    )
    if convos:
        renderer = DialogueMermaidRenderer()
        sections.extend(["## Dialogues & Embranchements", ""])
        for convo in convos:
            sections.extend([renderer.render_conversation_section(convo), ""])

    return "\n".join(sections).strip()


def inject_enrichment_blocks(
    rendered: str,
    names: list[str],
    retriever: RawArchiveRetriever | None,
    *,
    referenced_sources: Collection[str] | None = None,
) -> str:
    """Insert primary archive and dialogue blocks right above the Sources callout."""
    enrichment = render_enrichment_blocks(
        names, retriever, referenced_sources=referenced_sources
    )
    if not enrichment:
        return rendered
    pos = rendered.rfind("\n> [!cite]- ")
    if pos >= 0:
        return f"{rendered[:pos]}\n\n{enrichment}\n{rendered[pos:]}"
    return f"{rendered.rstrip()}\n\n{enrichment}\n"


def plan_digest_and_match(
    base_h: str,
    names: list[str],
    depth_mode: str,
    retriever: RawArchiveRetriever | None,
    prev_h: str,
    *,
    referenced_sources: Collection[str] | None = None,
) -> tuple[str, bool]:
    """Compute archive-aware manifest digest and incremental match flag."""
    enrich = render_enrichment_blocks(
        names, retriever, referenced_sources=referenced_sources
    )
    digest = (
        f"{base_h}:{content_hash({'d': depth_mode, 'e': enrich})[:12]}"
        if (depth_mode != "fast_batch" or enrich)
        else base_h
    )
    same = prev_h == digest or (
        retriever is None
        and depth_mode == "fast_batch"
        and prev_h.startswith(f"{base_h}:")
    )
    return digest, same


def _format_callout(
    kind: str, entry: RawArchiveEntry, *, max_chars: int = 4_000
) -> str:
    clean_body = strip_non_narrative_sections(sanitize_wikitext(entry.text)).strip()
    if not clean_body:
        return ""
    src = f" ({entry.url})" if entry.url else ""
    lines = [f"> [!{kind}]- {entry.title}{src}"]
    snippet = clean_body[:max_chars]
    lines.extend(f"> {ln}" if ln.strip() else ">" for ln in snippet.splitlines())
    if len(clean_body) > max_chars:
        lines.append("> *(… archive tronquée — texte intégral dans RawArchiveStore)*")
    return "\n".join(lines)
