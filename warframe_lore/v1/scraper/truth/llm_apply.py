"""Apply AI conflict adjudication verdicts and resolve workspace LLM configuration."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..adapters.outbound.llm.endpoint_probe import discover_reachable_endpoint
from ..adapters.outbound.llm.openai_compat import LlmBudget, OpenAiCompatLlmAdapter
from ..ports.outbound.llm import LlmPort
from .models import Claim, ConflictRecord, TemporalEvent

_NON_CONFLICT_VERDICTS = frozenset({
    "compatible",
    "character_opposition",
    "opposition_narrative",
    "distinct_subjects",
    "false_positive",
})
_TEMPORAL_VERDICTS = frozenset({"temporal_evolution", "evolution_temporelle"})


def apply_llm_verdict(
    conflict: ConflictRecord,
    verdict: str,
    winner: str,
    rationale: str,
    *,
    claims_by_id: dict[str, Claim],
    history: list[TemporalEvent],
    auto_resolve: bool = False,
) -> None:
    """Update ``conflict``, linked ``Claim`` items and ``history`` from AI verdict."""
    now = datetime.now(UTC).isoformat()
    v_norm = verdict.strip().lower().replace(" ", "_") or "contradiction"
    w_norm = winner.strip().upper()
    conflict.llm_verdict = f"{v_norm}: {rationale}" if rationale else v_norm
    claim_a = claims_by_id.get(conflict.claim_a_id)
    claim_b = claims_by_id.get(conflict.claim_b_id)

    if v_norm in _NON_CONFLICT_VERDICTS:
        conflict.status = "dismissed"
        conflict.resolved_at = now
        conflict.resolution_note = f"Filtré par IA ({v_norm})"
        if claim_a is not None:
            claim_a.status = "confirmed"
        if claim_b is not None:
            claim_b.status = "confirmed"
        return

    if v_norm in _TEMPORAL_VERDICTS:
        conflict.status = "obsolete"
        conflict.resolved_at = now
        conflict.resolution_note = "Évolution temporelle détectée par IA"
        _record_ai_supersession(conflict, w_norm, claim_a, claim_b, history, now)
        return

    if w_norm == "A":
        conflict.recommended = "keep_a"
    elif w_norm == "B":
        conflict.recommended = "keep_b"

    if auto_resolve and w_norm in {"A", "B"}:
        kept = "a" if w_norm == "A" else "b"
        conflict.status = f"resolved_{kept}"
        conflict.resolved_at = now
        conflict.resolution_note = f"Arbitrage IA : {rationale}"[:200]
        _record_ai_supersession(conflict, w_norm, claim_a, claim_b, history, now)


def _record_ai_supersession(
    conflict: ConflictRecord,
    winner: str,
    claim_a: Claim | None,
    claim_b: Claim | None,
    history: list[TemporalEvent],
    now: str,
) -> None:
    keep_a = winner != "B"
    win_claim, lose_claim = (claim_a, claim_b) if keep_a else (claim_b, claim_a)
    win_id = conflict.claim_a_id if keep_a else conflict.claim_b_id
    lose_id = conflict.claim_b_id if keep_a else conflict.claim_a_id
    win_val = conflict.value_a if keep_a else conflict.value_b
    lose_val = conflict.value_b if keep_a else conflict.value_a
    conflict.winning_claim_id = win_id
    if win_claim is not None:
        win_claim.status = "confirmed"
    if lose_claim is not None:
        lose_claim.status = "obsolete"
        lose_claim.valid_to = now
        lose_claim.superseded_by = win_id
    history.append(
        TemporalEvent(
            subject=conflict.subject,
            predicate=conflict.predicate,
            old_claim_id=lose_id,
            new_claim_id=win_id,
            old_value=lose_val,
            new_value=win_val,
            changed_at=now,
            source_id="ai_arbitration",
            reason="Arbitrage IA",
        )
    )


def resolve_workspace_truth_llm(workspace: Any, universe_id: str) -> LlmPort | None:
    """Resolve an active OpenAI-compatible LLM adapter for conflict verification."""
    caps = (
        workspace.capabilities_for(universe_id)
        if hasattr(workspace, "capabilities_for")
        else {}
    ) or {}
    ai_cfg = dict(caps.get("ai_synthesis") or {})
    fc_cfg = dict(caps.get("fact_check") or {})
    endpoint = str(
        ai_cfg.get("endpoint") or fc_cfg.get("endpoint") or "http://127.0.0.1:8080/v1"
    )
    model = str(ai_cfg.get("model") or fc_cfg.get("model") or "").strip()
    try:
        ep, models, _ = discover_reachable_endpoint(endpoint)
        fallback = models[0] if models else model
        chosen = model if model and model in models else fallback
        if not chosen:
            return None
        budget = LlmBudget(
            enabled=True, endpoint=ep, model=chosen, max_calls=25, max_tokens=0
        )
        return OpenAiCompatLlmAdapter(budget)
    except Exception:  # noqa: BLE001
        return None
