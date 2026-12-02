"""Map phase: batched LLM extraction driven by the declarative blueprint."""

from __future__ import annotations

import logging

from ..blueprint import Blueprint
from ..scraper.ports.outbound.llm import LlmPort, LlmRequest
from .documents import SourceChunk
from .models import ExtractedBatch
from .parsing import parse_extraction

logger = logging.getLogger(__name__)
MAX_BATCH_CHARS = 10_000

_PROMPT_TEMPLATE = (
    "You extract a comprehensive, strictly sourced knowledge graph from narrative "
    "documents. Return JSON only, with keys \"entities\" and \"relations\".\n"
    "entities: [{{\"name\": str, \"type\": one of [{entity_types}], "
    "\"aliases\": [str], \"attributes\": {{...}}, "
    "\"facts\": [{{\"statement\": str, \"source_id\": chunk id, \"arc\": str}}]}}]\n"
    "relations: [{{\"source\": entity name, \"target\": entity name, "
    "\"type\": one of [{relation_types}], \"arc\": str, \"evolution\": str, "
    "\"source_id\": chunk id}}]\n"
    "Domain attributes to populate in attributes when stated in the text:\n"
    "- event: era, date, order (integer or relative order)\n"
    "- arc: arc_kind (main, sub_arc, happening), summary\n"
    "- character: psychology, motivations, evolution, major_actions, minor_actions\n"
    "- faction: ideology, philosophy, objectives\n"
    "- polity: regime_type, origins, current_state, power_balance\n"
    "- concept: category, reality_status (real or fictional), narrative_role\n"
    "- lexicon: definition, usage_context\n"
    "Maximize graph connectivity: link every event to its actor characters, "
    "factions, narrative arc, location, and causal neighbors (TRIGGERS, "
    "CONSEQUENCE_OF, SIMULTANEOUS_WITH, PRECEDES). Every fact and relation MUST "
    "carry the exact chunk source_id. Zero invention.\n\n"
    "{chunks}"
)


def group_context_batches(
    chunks: list[SourceChunk], batch_size: int, max_chars: int = MAX_BATCH_CHARS
) -> list[list[SourceChunk]]:
    """Group chunks into context-safe batches respecting both count and char cap."""
    limit = max(1, batch_size)
    batches: list[list[SourceChunk]] = []
    cur: list[SourceChunk] = []
    cur_chars = 0
    for chunk in chunks:
        c_len = len(chunk.text)
        if cur and (len(cur) >= limit or cur_chars + c_len > max_chars):
            batches.append(cur)
            cur, cur_chars = [], 0
        cur.append(chunk)
        cur_chars += c_len
    if cur:
        batches.append(cur)
    return batches


def build_prompt(blueprint: Blueprint, chunks: list[SourceChunk]) -> str:
    """Render the extraction prompt for one batch of identified chunks."""
    blocks = [
        f"[CHUNK {chunk.chunk_id}]\n{chunk.text[:MAX_BATCH_CHARS]}\n[/CHUNK]"
        for chunk in chunks
    ]
    return _PROMPT_TEMPLATE.format(
        entity_types=", ".join(blueprint.entity_types),
        relation_types=", ".join(blueprint.relation_types),
        chunks="\n\n".join(blocks),
    )


def extract_batch(
    llm: LlmPort,
    blueprint: Blueprint,
    chunks: list[SourceChunk],
    *,
    max_tokens: int = 2048,
) -> ExtractedBatch | None:
    """Run one budgeted LLM call; return None when the call failed."""
    if not chunks:
        return ExtractedBatch()
    prompt = build_prompt(blueprint, chunks)
    try:
        response = llm.generate(
            LlmRequest(prompt=prompt, max_tokens=max_tokens, json_mode=True)
        )
    except Exception as exc:  # noqa: BLE001 - a single failed batch must not abort valid runs
        logger.warning("LLM extraction failed for %d chunk(s): %s", len(chunks), exc)
        return None
    return parse_extraction(response.text, blueprint, chunks)
