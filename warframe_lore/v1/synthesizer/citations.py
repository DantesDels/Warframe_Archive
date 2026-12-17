"""Collapsible raw-source callouts shared by every note level."""

from __future__ import annotations

from collections.abc import Iterable

from ..graph_engine.models import SourceExcerpt
from ..graph_engine.triage.filters import is_noise_document
from ..scraper.slugs import repair_mojibake

_EXCERPT_LIMIT = 300


def sources_callout(
    source_ids: Iterable[str],
    sources: dict[str, SourceExcerpt],
    title: str,
) -> list[str]:
    """Render unique narrative sources as a foldable Obsidian cite callout."""
    lines = [f"> [!cite]- {title}"]
    unique = [s for s in dict.fromkeys(source_ids) if s]
    rendered = 0
    for source_id in unique:
        excerpt = sources.get(source_id)
        if excerpt is None:
            if "::" in source_id:
                continue
            lines.append(f"> - `{source_id}`")
            rendered += 1
            continue
        if is_noise_document(excerpt.document_title, excerpt.url, excerpt.text):
            continue
        text = repair_mojibake(" ".join(excerpt.text.split()))[:_EXCERPT_LIMIT]
        label = repair_mojibake(excerpt.document_title or excerpt.url or source_id)
        lines.append(f"> - **{label}** (`{source_id}`) : {text}")
        rendered += 1
    if rendered == 0:
        lines.append("> (aucune source)")
    return lines
