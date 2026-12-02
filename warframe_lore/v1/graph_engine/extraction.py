"""Map phase: batched LLM extraction driven by the declarative blueprint."""

from __future__ import annotations

import logging

from ..blueprint import Blueprint
from ..scraper.ports.outbound.llm import LlmPort, LlmRequest
from .documents import SourceChunk
from .models import ExtractedBatch
from .parsing import parse_extraction

logger = logging.getLogger(__name__)
MAX_BATCH_CHARS = 9_000
DEFAULT_EXTRACT_MAX_TOKENS = 4_096

_SYSTEM_TEMPLATE = (
    "Extract a strictly sourced knowledge graph from the user's chunks.\n"
    "Output MINIFIED single-line JSON (no indentation) with keys "
    "\"entities\" and \"relations\". Omit empty fields/arrays.\n"
    "entities: [{{\"name\":str,\"type\":one of [{entity_types}],"
    "\"aliases\":[str],\"attributes\":{{...}},"
    "\"facts\":[{{\"statement\":str,\"source_id\":\"C0\",\"arc\":str}}]}}]\n"
    "relations: [{{\"source\":str,\"target\":str,\"type\":one of [{relation_types}],"
    "\"arc\":str,\"evolution\":str,\"source_id\":\"C0\"}}]\n"
    "Rules:\n"
    "- Use the short chunk ref (C0, C1, ...) as \"source_id\" to save tokens.\n"
    "- Keep at most 4 concise, high-value facts per entity; merge duplicates.\n"
    "- Populate domain attributes only when stated: event(era,date,order), "
    "arc(arc_kind,summary), character(psychology,motivations,evolution,"
    "major_actions,minor_actions), faction(ideology,philosophy,objectives), "
    "polity(regime_type,origins,current_state,power_balance), "
    "concept(category,reality_status,narrative_role), "
    "lexicon(definition,usage_context).\n"
    "- Link events to actors, factions, arcs, locations, and causal neighbors. "
    "Zero invention."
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


def build_system_prompt(blueprint: Blueprint) -> str:
    """Render the static system prompt cached across all extraction batches."""
    return _SYSTEM_TEMPLATE.format(
        entity_types=", ".join(blueprint.entity_types),
        relation_types=", ".join(blueprint.relation_types),
    )


def build_prompt(blueprint: Blueprint, chunks: list[SourceChunk]) -> str:
    """Render the user chunk batch payload with short ``C0..Cn`` refs."""
    _ = blueprint
    blocks = [
        f"[CHUNK {c.chunk_id}] (ref=C{i})\n{c.text[:MAX_BATCH_CHARS]}\n[/CHUNK]"
        for i, c in enumerate(chunks)
    ]
    return "\n\n".join(blocks)


def extract_batch(
    llm: LlmPort,
    blueprint: Blueprint,
    chunks: list[SourceChunk],
    *,
    max_tokens: int = DEFAULT_EXTRACT_MAX_TOKENS,
) -> ExtractedBatch | None:
    """Run one budgeted LLM call; return None when the call or JSON parse failed."""
    if not chunks:
        return ExtractedBatch()
    sys_prompt = build_system_prompt(blueprint)
    user_prompt = build_prompt(blueprint, chunks)
    try:
        response = llm.generate(
            LlmRequest(
                prompt=user_prompt,
                system_prompt=sys_prompt,
                max_tokens=max_tokens,
                json_mode=True,
            )
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM extraction failed for %d chunk(s): %s", len(chunks), exc)
        return None
    batch = parse_extraction(response.text, blueprint, chunks)
    if (
        not batch.entities
        and not batch.relations
        and not batch.unresolved_relations
        and '"name"' in response.text
    ):
        logger.warning("Discarding corrupted LLM JSON batch; will retry later")
        return None
    return batch
