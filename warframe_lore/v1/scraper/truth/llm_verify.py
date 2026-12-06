"""Single & batched LLM conflict verification and AI arbitration."""

from __future__ import annotations

from ...graph_engine.json_salvage import strip_reasoning
from ..ports.outbound.llm import LlmPort, LlmRequest
from ..semantic.runtime_helpers import can_call_llm
from .batch_verify import parse_conflict_json, verify_conflict_batch
from .llm_apply import apply_llm_verdict
from .models import Claim, ConflictRecord, TemporalEvent

_BATCH_SIZE = 10
_SINGLE_PROMPT = (
    "Compare two claims about the same subject/attribute and reply with JSON only: "
    "{{\"verdict\": \"contradiction\"|\"character_opposition\"|\"compatible\"|"
    "\"temporal_evolution\", \"winner\": \"A\"|\"B\"|\"none\", "
    "\"rationale\": \"explication courte en français\"}}.\n"
    "Important: if A and B are two opposing characters/factions in the story, "
    "two distinct items, or complementary facts, answer \"character_opposition\" "
    "or \"compatible\", NOT \"contradiction\".\n\n"
    "Subject: {subject}\nAttribute: {predicate}\n"
    "Claim A ({profile_a}): {value_a} | Evidence: {ev_a}\n"
    "Claim B ({profile_b}): {value_b} | Evidence: {ev_b}\n"
)


def verify_candidate_conflicts_with_llm(
    adapter: LlmPort,
    conflicts: list[ConflictRecord],
    *,
    claims: list[Claim] | None = None,
    history: list[TemporalEvent] | None = None,
    auto_resolve: bool = False,
    max_tokens: int = 256,
) -> int:
    """Verify open candidate conflicts via LLM (single or batched by 10)."""
    open_items = [c for c in conflicts if c.status == "open"]
    if not open_items or not can_call_llm(adapter):
        return 0
    claims_by_id = {c.id: c for c in (claims or [])}
    hist = history if history is not None else []
    if len(open_items) == 1:
        return _verify_single(
            adapter, open_items[0], claims_by_id, hist, auto_resolve, max_tokens
        )
    verified = 0
    for start in range(0, len(open_items), _BATCH_SIZE):
        if not can_call_llm(adapter):
            break
        batch = open_items[start : start + _BATCH_SIZE]
        verified += verify_conflict_batch(
            adapter, batch, claims_by_id, hist, auto_resolve
        )
    return verified


def _verify_single(
    adapter: LlmPort,
    conflict: ConflictRecord,
    claims_by_id: dict[str, Claim],
    history: list[TemporalEvent],
    auto_resolve: bool,
    max_tokens: int,
) -> int:
    prompt = _SINGLE_PROMPT.format(
        subject=conflict.subject,
        predicate=conflict.predicate,
        profile_a=conflict.source_a_profile,
        value_a=conflict.value_a,
        ev_a=conflict.evidence_a[:220],
        profile_b=conflict.source_b_profile,
        value_b=conflict.value_b,
        ev_b=conflict.evidence_b[:220],
    )
    try:
        resp = adapter.generate(LlmRequest(prompt=prompt, max_tokens=max_tokens))
    except Exception:  # noqa: BLE001
        return 0
    parsed = parse_conflict_json(strip_reasoning(resp.text))
    if not parsed:
        return 0
    apply_llm_verdict(
        conflict,
        str(parsed.get("verdict", "")),
        str(parsed.get("winner", "")),
        str(parsed.get("rationale", ""))[:200],
        claims_by_id=claims_by_id,
        history=history,
        auto_resolve=auto_resolve,
    )
    return 1
