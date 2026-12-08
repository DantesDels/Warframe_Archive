"""Hybrid grounded LLM prose writer with deterministic zero-hallucination fallback."""

from __future__ import annotations

import logging
from typing import Any

from ...graph_engine.parsing import strip_reasoning
from ...scraper.collect.wikitext.sanitize import sanitize_wikitext
from ...scraper.ports.outbound.llm import LlmPort, LlmRequest
from ...scraper.semantic.models import canonical_key
from .batch_prose import has_llm_budget
from .batch_prose import prefetch_batched_narratives as _prefetch_impl

logger = logging.getLogger(__name__)
NARRATIVE_TOKEN = "<!-- LLM_NARRATIVE -->"
_LEAD_KEYS = ("summary", "definition", "origins", "ideology")
_LEAK_TOKENS = ("type=", "chunk=", "domain=")
_PROSE_SYSTEM = (
    "Tu rédiges une section encyclopédique factuelle en français à partir des "
    "seuls faits et attributs sourcés fournis. Interdiction absolue d'inventer, "
    "d'extrapoler ou d'ajouter des méta-commentaires. Rédige 1 à 3 paragraphes "
    "fluides et précis, sans titre Markdown."
)


def build_narrative_context(
    subject: str, domain: str, facts: list[str],
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the grounded context dict passed to ``inject_llm_narrative``."""
    clean_attrs = {
        str(k): v for k, v in (attributes or {}).items() if v not in (None, "", [], {})
    }
    return {
        "subject": subject, "domain": domain,
        "facts": [f for f in facts if f.strip()], "attributes": clean_attrs,
    }


def deterministic_prose(context: dict[str, Any]) -> str:
    """Assemble strictly factual, deduplicated fallback prose without calling an LLM."""
    attrs: dict[str, Any] = context.get("attributes") or {}
    facts: list[str] = context.get("facts") or []
    candidates = [
        *(str(attrs.get(k) or "") for k in _LEAD_KEYS),
        *(str(s or "") for s in facts[:6]),
    ]
    parts: list[str] = []
    seen_keys: list[str] = []
    for raw in candidates:
        san = sanitize_wikitext(raw, preserve_wikilinks=True)
        clean = " ".join(san.split()).strip()
        if not clean or any(tok in clean.lower() for tok in _LEAK_TOKENS):
            continue
        key = canonical_key(clean)
        if not key or any(key == sk or key in sk for sk in seen_keys):
            continue
        sent = clean if clean.endswith((".", "!", "?", "»")) else f"{clean}."
        hit = next((i for i, sk in enumerate(seen_keys) if sk in key), -1)
        if hit >= 0:
            parts[hit], seen_keys[hit] = sent, key
        else:
            parts.append(sent)
            seen_keys.append(key)
    return " ".join(parts) if parts else "*Synthèse en attente de faits sourcés.*"


def synthesize_grounded_prose(
    llm: LlmPort | None, context: dict[str, Any], *, max_tokens: int = 500
) -> str:
    """Generate grounded LLM prose for one item, falling back deterministically."""
    fallback = deterministic_prose(context)
    facts: list[str] = context.get("facts") or []
    attrs: dict[str, Any] = context.get("attributes") or {}
    if llm is None or (not facts and not attrs) or not has_llm_budget(llm):
        return fallback
    attr_lines = "\n".join(f"- {k}: {v}" for k, v in sorted(attrs.items())) or "—"
    fact_lines = "\n".join(f"- {f}" for f in facts[:8]) or "—"
    prompt = (
        f"Sujet : {context.get('subject', '')} ({context.get('domain', 'entité')})\n"
        f"Attributs :\n{attr_lines}\n\nFaits sourcés :\n{fact_lines}"
    )
    req = LlmRequest(prompt=prompt, system_prompt=_PROSE_SYSTEM, max_tokens=max_tokens)
    try:
        text = strip_reasoning(llm.generate(req).text)
        bad = not text or text.startswith(("{", "[", "```json"))
        return fallback if bad else text
    except Exception:  # noqa: BLE001
        logger.warning("Grounded prose fallback used for %s", context.get("subject"))
        return fallback


def prefetch_batched_narratives(
    items: list[tuple[str, dict[str, Any]]],
    llm: LlmPort | None, *, max_workers: int = 1,
) -> dict[str, str]:
    """Synthesize encyclopedic prose in batches of 8 for top central notes."""
    return _prefetch_impl(
        items, llm, synthesize_grounded_prose, max_workers=max_workers
    )


def inject_llm_narrative(
    body: str, llm: LlmPort | None,
    context: dict[str, Any] | None, *, prefetched: str | None = None,
) -> str:
    """Replace ``NARRATIVE_TOKEN`` in ``body`` with prefetched or grounded prose."""
    if NARRATIVE_TOKEN not in body:
        return body
    if not context:
        return body.replace(NARRATIVE_TOKEN, "*Aucun fait disponible.*")
    prose = prefetched or (
        synthesize_grounded_prose(llm, context) if llm else deterministic_prose(context)
    )
    return body.replace(NARRATIVE_TOKEN, prose)
