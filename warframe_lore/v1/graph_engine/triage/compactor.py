"""Document-level lore compaction and cross-mirror deduplication."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from ...scraper.collect.wikitext.sanitize import sanitize_wikitext
from ..documents import SourceChunk
from .digest_helpers import (
    TriageResult,
    dedupe_and_cap,
    doc_char_budget,
    infer_title,
    subject_key,
)
from .filters import NoisePolicy, is_noise_chunk, score_chunk

__all__ = [
    "MAX_CORPUS_DIGESTS",
    "SMALL_CORPUS_PASSTHROUGH",
    "TriageResult",
    "triage_and_compact_chunks",
]

SMALL_CORPUS_PASSTHROUGH = 60
MAX_CORPUS_DIGESTS = 140


def triage_and_compact_chunks(
    chunks: list[SourceChunk],
    titles: dict[str, str] | None = None,
    *,
    max_digests: int = MAX_CORPUS_DIGESTS,
    policy: NoisePolicy | None = None,
) -> TriageResult:
    """Filter noise, deduplicate wiki mirrors, and build per-document lore digests."""
    title_map = titles or {}
    sanitized_chunks = [replace(c, text=sanitize_wikitext(c.text)) for c in chunks]
    if len(sanitized_chunks) <= SMALL_CORPUS_PASSTHROUGH:
        kept = [
            c
            for c in sanitized_chunks
            if c.text
            and not is_noise_chunk(
                c, title_map.get(c.document_id, ""), strict=False, policy=policy
            )
        ]
        kept_set = {c.chunk_id for c in kept}
        return TriageResult(
            digests=kept,
            represented_ids={c.chunk_id: [c.chunk_id] for c in kept},
            skipped_ids=[
                c.chunk_id for c in sanitized_chunks if c.chunk_id not in kept_set
            ],
        )

    by_doc: dict[str, list[SourceChunk]] = defaultdict(list)
    skipped: list[str] = []
    for chunk in sanitized_chunks:
        doc_key = chunk.url or chunk.document_id
        title = infer_title(chunk, title_map)
        if is_noise_chunk(chunk, title, strict=True, policy=policy):
            skipped.append(chunk.chunk_id)
        else:
            by_doc[doc_key].append(chunk)

    candidates: list[tuple[float, str, SourceChunk, list[str]]] = []
    for doc_chunks in by_doc.values():
        title = infer_title(doc_chunks[0], title_map)
        subj_key = subject_key(title, doc_chunks[0].url)
        digest, rep_ids, doc_score = _build_doc_digest(doc_chunks, title)
        if digest is None:
            skipped.extend(c.chunk_id for c in doc_chunks)
            continue
        candidates.append((doc_score, subj_key, digest, rep_ids))

    candidates.sort(key=lambda item: item[0], reverse=True)
    return dedupe_and_cap(candidates, skipped, max_digests)


def _build_doc_digest(
    doc_chunks: list[SourceChunk], title: str
) -> tuple[SourceChunk | None, list[str], float]:
    scored = [(idx, score_chunk(c, title), c) for idx, c in enumerate(doc_chunks)]
    scored.sort(key=lambda item: item[1], reverse=True)
    budget = doc_char_budget(doc_chunks[0].url, title)
    chosen: list[tuple[int, SourceChunk]] = []
    used = 0
    for idx, _sc, ch in scored:
        snippet = ch.text.strip()
        if used and used + len(snippet) > budget:
            continue
        chosen.append((idx, ch))
        used += len(snippet)
        if used >= budget:
            break
    if not chosen:
        return None, [], 0.0
    chosen.sort(key=lambda item: item[0])
    lead = chosen[0][1]
    body = "\n\n".join(c.text.strip()[:budget] for _, c in chosen)
    if len(body) < 120:
        return None, [], 0.0
    header = f"Document: {title}\n" if title else ""
    digest = SourceChunk(
        chunk_id=lead.chunk_id,
        document_id=lead.document_id,
        source_id=lead.source_id,
        text=f"{header}{body[:budget]}",
        url=lead.url,
        section=lead.section,
        version=lead.version,
    )
    doc_score = scored[0][1] + min(2.5, len(doc_chunks) * 0.08)
    if title.lower().endswith("/quotes") or "/quotes" in lead.url.lower():
        doc_score *= 0.45
    return digest, [c.chunk_id for c in doc_chunks], doc_score
