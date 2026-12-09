"""Map phase: high-density batched LLM extraction driven by the blueprint."""

from __future__ import annotations

import logging

from ..blueprint import Blueprint
from ..scraper.ports.outbound.llm import LlmPort, LlmRequest
from .documents import SourceChunk
from .models import ExtractedBatch
from .parsing import parse_extraction

logger = logging.getLogger(__name__)
MAX_BATCH_CHARS = 18_500
MAX_PROMPT_CHARS = 9_000
DEFAULT_EXTRACT_MAX_TOKENS = 4_096

_SYSTEM_TEMPLATE = (
    "Extract a strictly sourced encyclopedic knowledge graph from [CHUNK] blocks.\n"
    "Output ONLY compact pipe-delimited lines (no prose, no JSON, no fences):\n"
    "E|Name|type|Alias1;Alias2|EraOrArc|C0|Complete factual sentence|key=val;key=val\n"
    "R|SubjectEntity|RELATION_TYPE|ObjectEntity|EraOrArc|C0|Short role or cause\n"
    "STRICT type (MUST be one of these exact words): {entity_types}\n"
    "STRICT RELATION_TYPE (MUST be one of these exact words): {relation_types}\n"
    "MANDATORY ORDER:\n"
    "- FIRST write one E| line for every proper entity of every chunk.\n"
    "  Never name an entity in an R| line before declaring it with its E| line.\n"
    "- THEN write R| lines for those entities (aim 10-14):\n"
    "  * Causal chains: TRIGGERS (déclenche), CONSEQUENCE_OF (conséquence_de), "
    "PRECEDES.\n"
    "  * Event actors/factions: INVOLVES_ACTOR (implique_acteur), "
    "INVOLVES_FACTION (implique_faction).\n"
    "  * Affiliations/conflicts: BELONGS_TO (membre_de), LEADS, "
    "OPPOSES (opposé_à), ALLIED_WITH.\n"
    "  * Governance/lexicon: GOVERNS (gouverne) for rulers of a territory, "
    "DEFINES/EXPLAINS for a term and what defines it.\n"
    "Rules:\n"
    "- Put real proper entity names from text in Name, SubjectEntity, ObjectEntity.\n"
    "- An Alias MUST be another proper name or an exclusive nickname found in "
    "the text. NEVER a generic noun, a role, a title, an adjective, a participle "
    "or the title of another document.\n"
    "- Never put generic nouns (players, child, general, night, relay) as aliases.\n"
    "- Type as lexicon ONLY a coined universe-specific term explicitly defined in "
    "the text, and put its definition in key=val definition=. Use concept for "
    "real-world notions, gameplay systems or mechanics.\n"
    "- For factions, orders and regimes, fill ideology and regime_type when the "
    "text states their doctrine, rule or goals.\n"
    "- Column 5 (EraOrArc) MUST be a named in-universe era or narrative arc, else -.\n"
    "  NEVER put chunk ids (C0), version numbers (15.5), release dates, or types.\n"
    "- Column 6 MUST be the exact chunk ref (C0, C1, ...). Write - for empty cells.\n"
    "- Column 7 of E| MUST be a complete sentence (NEVER key=val, type=, chunk=).\n"
    "- Only classify true historical/narrative happenings as event (NEVER enemies, "
    "weapons, game mechanics, or trailers).\n"
    "- Optional key=val keys: era, date, order, arc_kind, psychology, motivations, "
    "evolution, major_actions, ideology, philosophy, objectives, regime_type, "
    "origins, current_state, category, narrative_role, definition."
)


def group_context_batches(
    chunks: list[SourceChunk], batch_size: int, max_chars: int = MAX_PROMPT_CHARS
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
    """Run one budgeted LLM call; return None when the call or parse failed."""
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
                json_mode=False,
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
        and ('"name"' in response.text or "E|" in response.text)
    ):
        logger.warning("Discarding unparseable LLM batch; will retry later")
        return None
    return batch
