"""Title inference, char budgets and mirror deduplication for lore compaction."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import unquote, urlparse

from ...scraper.semantic.models import canonical_key
from ..documents import SourceChunk


@dataclass(slots=True)
class TriageResult:
    """Compacted digest chunks plus full provenance mapping back to raw chunks."""

    digests: list[SourceChunk] = field(default_factory=list)
    represented_ids: dict[str, list[str]] = field(default_factory=dict)
    skipped_ids: list[str] = field(default_factory=list)


def infer_title(chunk: SourceChunk, title_map: dict[str, str]) -> str:
    """Infer the human-readable page title for ``chunk`` from URL or document ID."""
    if chunk.url and chunk.url in title_map:
        return title_map[chunk.url]
    if chunk.url:
        tail = unquote(urlparse(chunk.url).path.rstrip("/").rsplit("/", 1)[-1])
        if tail and tail.lower() not in {"en", "fr", "index.html"}:
            return tail.replace("_", " ")
    mapped = title_map.get(chunk.document_id, "")
    return mapped if mapped else chunk.document_id


def subject_key(title: str, url: str) -> str:
    """Normalize a page title into a mirror-agnostic canonical subject key."""
    has_prefix = ":" in title and len(title) > 14
    clean = title.split(":", 1)[-1].strip() if has_prefix else title
    return canonical_key(clean or url)


def doc_char_budget(url: str, title: str) -> int:
    """Return per-document character budget adapted to page archetype."""
    ul, tl = url.lower(), title.lower()
    if "wikipedia.org" in ul:
        return 3_400
    if "/quotes" in ul or tl.endswith("/quotes"):
        return 900
    if "/transcript" in ul or "messenger" in ul:
        return 1_400
    return 2_100


def dedupe_and_cap(
    candidates: list[tuple[float, str, SourceChunk, list[str]]],
    skipped: list[str],
    max_digests: int,
) -> TriageResult:
    """Keep top-scoring unique subject digests up to ``max_digests``."""
    by_subject: dict[str, tuple[SourceChunk, list[str]]] = {}
    ordered_keys: list[str] = []
    for _score, subj_key, digest, rep_ids in candidates:
        key = subj_key or digest.chunk_id
        if key in by_subject:
            by_subject[key][1].extend(rep_ids)
            continue
        if len(ordered_keys) >= max_digests:
            skipped.extend(rep_ids)
            continue
        by_subject[key] = (digest, list(rep_ids))
        ordered_keys.append(key)
    digests = [by_subject[k][0] for k in ordered_keys]
    rep_map = {by_subject[k][0].chunk_id: by_subject[k][1] for k in ordered_keys}
    return TriageResult(digests=digests, represented_ids=rep_map, skipped_ids=skipped)
