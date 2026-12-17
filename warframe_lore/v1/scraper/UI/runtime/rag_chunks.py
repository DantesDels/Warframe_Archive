"""Section-aware chunk generation for LLM/RAG export writers."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ....graph_engine.triage.noise_policy import SKIP_SECTIONS
from ...collect.wikitext.sanitize import (
    sanitize_wikitext,
    strip_non_narrative_sections,
)
from ...use_cases.pipeline.chunking import chunk_text as _chunk


def iter_doc_chunks(doc: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """Yield sanitized (text, section_title) pairs, skipping technical sections."""
    sections = doc.get("sections")
    if isinstance(sections, list) and sections:
        for section in sections:
            if not isinstance(section, dict):
                continue
            title = str(section.get("section") or "").strip()
            sec_low = title.lower()
            if sec_low and any(tok in sec_low for tok in SKIP_SECTIONS):
                continue
            raw_content = str(section.get("contenu") or "").strip()
            content = strip_non_narrative_sections(sanitize_wikitext(raw_content))
            for chunk in _chunk(content):
                if chunk.strip():
                    yield chunk, title
        return
    raw_fallback = str(doc.get("content_markdown") or doc.get("content") or "")
    fallback = strip_non_narrative_sections(sanitize_wikitext(raw_fallback))
    for chunk in _chunk(fallback):
        if chunk.strip():
            yield chunk, ""
