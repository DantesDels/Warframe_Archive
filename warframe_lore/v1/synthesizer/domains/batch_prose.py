"""Batched Stage-3 grounded prose synthesis for fast encyclopedic Vault writes."""

from __future__ import annotations

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, cast

from ...graph_engine.parsing import strip_reasoning
from ...scraper.ports.outbound.llm import LlmPort, LlmRequest

_BATCH_PROSE_SIZE = 8
_MAX_AI_NOTES_PER_PASS = 32
_TAG_SPLIT_RE = re.compile(r"\[N(\d+)\]\s*")

_BATCH_PROSE_SYSTEM = (
    "Tu rédiges des introductions encyclopédiques factuelles en français à partir "
    "des seuls faits sourcés fournis (zéro invention, aucun titre Markdown).\n"
    "Pour chaque entrée [Ni], rédige 2 à 4 phrases fluides et précises sur une "
    "seule ligne préfixée exactement par [Ni] :\n"
    "[N0] Paragraphe encyclopédique...\n[N1] Paragraphe encyclopédique..."
)


def has_llm_budget(llm: Any) -> bool:
    """Return True when ``llm`` still has remaining call and token budget."""
    for attr in ("remaining_calls", "remaining_tokens"):
        fn = getattr(llm, attr, None)
        if callable(fn) and cast(Callable[[], int], fn)() <= 0:
            return False
    return True


def prefetch_batched_narratives(
    items: list[tuple[str, dict[str, Any]]],
    llm: LlmPort | None,
    single_fn: Callable[[LlmPort | None, dict[str, Any]], str],
    *,
    max_workers: int = 1,
) -> dict[str, str]:
    """Synthesize encyclopedic prose in batches of 8 to keep Stage 3 under ~90s."""
    if llm is None or not items or not has_llm_budget(llm):
        return {}
    ranked = sorted(
        items,
        key=lambda kv: (
            len(kv[1].get("facts") or []) * 2 + len(kv[1].get("attributes") or {})
        ),
        reverse=True,
    )[:_MAX_AI_NOTES_PER_PASS]
    if len(ranked) == 1:
        key, ctx = ranked[0]
        return {key: single_fn(llm, ctx)}
    chunks = [
        ranked[i : i + _BATCH_PROSE_SIZE]
        for i in range(0, len(ranked), _BATCH_PROSE_SIZE)
    ]
    out: dict[str, str] = {}
    step = max(1, max_workers)
    for start in range(0, len(chunks), step):
        if not has_llm_budget(llm):
            break
        win = chunks[start : start + step]
        if len(win) == 1 or step == 1:
            out.update(_run_prose_batch(llm, win[0]))
        else:
            with ThreadPoolExecutor(max_workers=len(win)) as pool:
                for res in pool.map(lambda c: _run_prose_batch(llm, c), win):
                    out.update(res)
    return out


def _run_prose_batch(
    llm: LlmPort, chunk: list[tuple[str, dict[str, Any]]]
) -> dict[str, str]:
    blocks: list[str] = []
    for idx, (_key, ctx) in enumerate(chunk):
        raw_attrs = (ctx.get("attributes") or {}).items()
        attrs = "; ".join(
            f"{k}={v}" for k, v in sorted(raw_attrs) if k != "summary"
        )[:320]
        facts = " | ".join((ctx.get("facts") or [])[:5])[:550]
        blocks.append(
            f"[N{idx}] {ctx.get('subject', '')} ({ctx.get('domain', '')}) — "
            f"Attributs: {attrs or '-'} — Faits: {facts or '-'}"
        )
    try:
        resp = llm.generate(
            LlmRequest(
                prompt="\n".join(blocks),
                system_prompt=_BATCH_PROSE_SYSTEM,
                max_tokens=115 * len(chunk),
            )
        )
    except Exception:  # noqa: BLE001
        return {}
    cleaned = strip_reasoning(resp.text).strip()
    if not cleaned:
        return {}
    parts = _TAG_SPLIT_RE.split(cleaned)
    if len(parts) < 3:
        if not cleaned.startswith(("{", "```json")):
            return {k: cleaned for k, _ in chunk}
        return {}
    parsed: dict[str, str] = {}
    for i in range(1, len(parts) - 1, 2):
        slot = int(parts[i])
        body = parts[i + 1].strip()
        if 0 <= slot < len(chunk) and body:
            parsed[chunk[slot][0]] = body
    return parsed
