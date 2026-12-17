"""RAG dossier builder and deterministic fallback for DeepRagSectionWriter."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from ...modalities.retriever import RawArchiveRetriever
from ...scraper.collect.wikitext.sanitize import (
    sanitize_wikitext,
    strip_non_narrative_sections,
)
from ...scraper.semantic.models import canonical_key
from ..domains.llm_writer import deterministic_prose


def build_rag_dossier(
    retriever: RawArchiveRetriever | None,
    names: list[str],
    context: dict[str, Any],
    *,
    referenced_sources: Collection[str] | None = None,
) -> str:
    """Assemble strictly scoped graph facts, archives and dialogues into a dossier."""
    parts: list[str] = []
    attrs = context.get("attributes") or {}
    if attrs:
        attr_txt = "; ".join(f"{k}: {v}" for k, v in sorted(attrs.items()))
        parts.append(f"[ATTRIBUTS DU GRAPHE]\n{attr_txt[:900]}")
    facts = context.get("facts") or []
    if facts:
        parts.append("[FAITS ÉTABLIS]\n" + "\n".join(f"- {f}" for f in facts[:12]))
    if retriever is not None and names:
        canonical = names[:1]
        entries = retriever.retrieve_entries(
            canonical,
            top_k=4,
            referenced_sources=referenced_sources,
            require_subject_match=True,
        )
        for idx, entry in enumerate(entries):
            clean_txt = strip_non_narrative_sections(
                sanitize_wikitext(entry.text)
            )[:1_500]
            if clean_txt:
                hdr = f"[SOURCE {idx + 1} ({entry.modality}) — {entry.title}]"
                parts.append(f"{hdr}\n{clean_txt}")
        convos = retriever.retrieve_conversations(
            canonical, max_conversations=2, referenced_sources=referenced_sources
        )
        for convo in convos:
            sample = [
                f"{n.speaker}: {n.text}"
                for n in list(convo.nodes.values())[:10]
                if n.text and n.node_kind in {"speech", "choice"}
            ]
            if sample:
                parts.append(f"[DIALOGUE — {convo.title}]\n" + "\n".join(sample)[:900])
    return "\n\n".join(parts)


def deterministic_deep_fallback(
    context: dict[str, Any],
    retriever: RawArchiveRetriever | None,
    names: list[str],
) -> str:
    """Render graph prose plus excerpts only from direct-title documents."""
    lead = deterministic_prose(context)
    if retriever is None or not names:
        return lead
    entries = retriever.retrieve_entries(
        names[:1],
        modalities=("narrative_article", "primary_archive"),
        top_k=2,
        canonical_title_only=True,
    )
    lead_key = canonical_key(lead)
    excerpts: list[str] = []
    for entry in entries:
        stripped = strip_non_narrative_sections(sanitize_wikitext(entry.text))
        clean = stripped.strip()[:900]
        ckey = canonical_key(clean[:160])
        if clean and ckey and ckey not in lead_key:
            excerpts.append(clean)
    return lead + "\n\n" + "\n\n".join(excerpts) if excerpts else lead
