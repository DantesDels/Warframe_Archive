"""Batched multi-conflict LLM verification helper."""

from __future__ import annotations

import json
import re
from typing import Any

from ...graph_engine.json_salvage import strip_reasoning
from ..ports.outbound.llm import LlmPort, LlmRequest
from .llm_apply import apply_llm_verdict
from .models import Claim, ConflictRecord, TemporalEvent

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)

_BATCH_SYSTEM = (
    "Tu es un arbitre éditorial encyclopédique. Pour chaque candidat [Ci], détermine "
    "s'il s'agit d'une VRAIE contradiction factuelle entre deux sources sur le même "
    "sujet, ou d'un faux positif :\n"
    "- character_opposition : opposition narrative entre 2 personnages/factions "
    "ou 2 entités distinctes.\n"
    "- compatible : faits complémentaires, alias ou multi-appartenance.\n"
    "- temporal_evolution : évolution chronologique dans l'histoire.\n"
    "- contradiction : vraie contradiction factuelle entre source A et source B.\n"
    "Réponds UNIQUEMENT avec une ligne par candidat au format :\n"
    "C0|<verdict>|<A|B|none>|<explication courte en français>"
)


def parse_conflict_json(text: str) -> dict[str, Any]:
    """Parse a JSON object from raw or markdown-fenced LLM text."""
    raw = text.strip()
    if not raw:
        return {}
    if match := _FENCE_RE.search(raw):
        raw = match.group(1)
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def verify_conflict_batch(
    adapter: LlmPort,
    batch: list[ConflictRecord],
    claims_by_id: dict[str, Claim],
    history: list[TemporalEvent],
    auto_resolve: bool,
) -> int:
    """Adjudicate up to 10 candidate conflicts in a single LLM call."""
    lines = [
        f"[C{i}] Sujet={c.subject} | Attribut={c.predicate} | "
        f"A({c.source_a_profile})={c.value_a} ({c.evidence_a[:140]}) | "
        f"B({c.source_b_profile})={c.value_b} ({c.evidence_b[:140]})"
        for i, c in enumerate(batch)
    ]
    try:
        resp = adapter.generate(
            LlmRequest(
                prompt="\n".join(lines),
                system_prompt=_BATCH_SYSTEM,
                max_tokens=90 * len(batch),
            )
        )
    except Exception:  # noqa: BLE001
        return 0
    cleaned = strip_reasoning(resp.text)
    count = 0
    for raw in cleaned.splitlines():
        parts = raw.strip().lstrip("-* ").split("|")
        if len(parts) < 3:
            continue
        m = re.match(r"^\[?C(\d+)\]?$", parts[0].strip(), re.IGNORECASE)
        if not m:
            continue
        idx = int(m.group(1))
        if 0 <= idx < len(batch):
            rat = parts[3].strip()[:200] if len(parts) > 3 else ""
            apply_llm_verdict(
                batch[idx],
                parts[1],
                parts[2],
                rat,
                claims_by_id=claims_by_id,
                history=history,
                auto_resolve=auto_resolve,
            )
            count += 1
    if count == 0 and (single := parse_conflict_json(cleaned)):
        for item in batch:
            apply_llm_verdict(
                item,
                str(single.get("verdict", "")),
                str(single.get("winner", "")),
                str(single.get("rationale", ""))[:200],
                claims_by_id=claims_by_id,
                history=history,
                auto_resolve=auto_resolve,
            )
        return len(batch)
    return count
