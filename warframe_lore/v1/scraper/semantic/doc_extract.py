"""Per-document chunk extraction: rules plus optional budgeted LLM enrichment."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from ..ports.outbound.llm import LlmPort
from ..UI.runtime.rag_chunks import iter_doc_chunks
from .llm_extract import enrich_chunk_with_llm
from .models import Entity, Mention, Relation
from .rules import doc_taxonomy, extract_chunk_rules
from .runtime_helpers import can_call_llm

_MAX_RULE_CHUNKS_PER_DOC = 64


def extract_doc_entities(
    hydrated: dict[str, Any],
    adapter: LlmPort | None,
    tax_counts: Counter[str],
    *,
    should_stop: Callable[[], bool] | None = None,
) -> tuple[list[Entity], list[Relation], list[Mention], int]:
    """Extract entities, relations and mentions from chunks of one document."""
    doc_id = str(hydrated.get("id") or "doc")
    url = str(hydrated.get("url") or "")
    title = str(hydrated.get("title") or "")
    ents: list[Entity] = []
    rels: list[Relation] = []
    mens: list[Mention] = []
    chunk_count = 0
    for idx, (chunk, section) in enumerate(iter_doc_chunks(hydrated)):
        if not chunk.strip():
            continue
        if chunk_count >= _MAX_RULE_CHUNKS_PER_DOC:
            break
        chunk_count += 1
        chunk_id = f"{doc_id}::{idx}"
        tax = doc_taxonomy(hydrated, section)
        tax_counts.update(tax)
        c_ents, c_rels, c_mens = extract_chunk_rules(
            chunk,
            doc_id=doc_id,
            chunk_id=chunk_id,
            url=url,
            doc_title=title if idx == 0 else "",
            taxonomy=tax,
        )
        ents.extend(c_ents)
        rels.extend(c_rels)
        mens.extend(c_mens)
        if adapter is not None and can_call_llm(adapter):
            if should_stop is not None and should_stop():
                break
            l_ents, l_rels, l_mens = enrich_chunk_with_llm(
                adapter,
                chunk,
                doc_id=doc_id,
                chunk_id=chunk_id,
                url=url,
                taxonomy=tax,
            )
            ents.extend(l_ents)
            rels.extend(l_rels)
            mens.extend(l_mens)
    return ents, rels, mens, chunk_count
