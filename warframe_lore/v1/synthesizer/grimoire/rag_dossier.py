"""RAG dossier builder and deterministic fallback for DeepRagSectionWriter."""

from __future__ import annotations

from typing import Any

from ...modalities.retriever import RawArchiveRetriever
from ..domains.llm_writer import deterministic_prose


def build_rag_dossier(
    retriever: RawArchiveRetriever | None,
    names: list[str],
    context: dict[str, Any],
) -> str:
    """Assemble graph facts, archives and dialogues into one RAG dossier."""
    parts: list[str] = []
    attrs = context.get("attributes") or {}
    if attrs:
        attr_txt = "; ".join(f"{k}: {v}" for k, v in sorted(attrs.items()))
        parts.append(f"[ATTRIBUTS DU GRAPHE]\n{attr_txt[:900]}")
    facts = context.get("facts") or []
    if facts:
        parts.append("[FAITS ÉTABLIS]\n" + "\n".join(f"- {f}" for f in facts[:12]))
    if retriever is not None and names:
        for idx, entry in enumerate(retriever.retrieve_entries(names, top_k=4)):
            parts.append(
                f"[SOURCE {idx + 1} ({entry.modality}) — {entry.title}]\n"
                f"{entry.text[:1_500]}"
            )
        for convo in retriever.retrieve_conversations(names, max_conversations=2):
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
    """Render deterministic graph prose plus top uncompacted archive excerpts."""
    lead = deterministic_prose(context)
    if retriever is None or not names:
        return lead
    entries = retriever.retrieve_entries(
        names, modalities=("narrative_article", "primary_archive"), top_k=2
    )
    excerpts = [
        e.text.strip()[:900]
        for e in entries
        if e.text.strip() and e.text.strip()[:120] not in lead
    ]
    return lead + "\n\n" + "\n\n".join(excerpts) if excerpts else lead
