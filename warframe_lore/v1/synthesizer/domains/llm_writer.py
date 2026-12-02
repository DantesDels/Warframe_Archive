"""Hybrid grounded LLM prose writer with deterministic zero-hallucination fallback."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, cast

from ...graph_engine.parsing import strip_reasoning
from ...scraper.ports.outbound.llm import LlmPort, LlmRequest

logger = logging.getLogger(__name__)
NARRATIVE_TOKEN = "<!-- LLM_NARRATIVE -->"

_PROSE_SYSTEM = (
    "Tu rédiges une section encyclopédique factuelle en français à partir des "
    "seuls faits et attributs sourcés fournis. Interdiction absolue d'inventer, "
    "d'extrapoler ou d'ajouter des méta-commentaires. Rédige 1 à 3 paragraphes "
    "fluides et précis, sans titre Markdown."
)


def build_narrative_context(
    subject: str,
    domain: str,
    facts: list[str],
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the grounded context dict passed to ``inject_llm_narrative``."""
    clean_attrs = {
        str(k): v
        for k, v in (attributes or {}).items()
        if v not in (None, "", [], {})
    }
    return {
        "subject": subject,
        "domain": domain,
        "facts": [f for f in facts if f.strip()],
        "attributes": clean_attrs,
    }


def deterministic_prose(context: dict[str, Any]) -> str:
    """Assemble strictly factual fallback prose without calling an LLM."""
    attrs: dict[str, Any] = context.get("attributes") or {}
    facts: list[str] = context.get("facts") or []
    parts: list[str] = []
    for key in ("summary", "definition", "origins", "ideology"):
        val = str(attrs.get(key) or "").strip()
        if val:
            parts.append(val if val.endswith(".") else f"{val}.")
    for stmt in facts[:6]:
        clean = stmt.strip()
        if clean and clean not in parts:
            parts.append(clean if clean.endswith((".", "!", "?")) else f"{clean}.")
    return " ".join(parts) if parts else "*Synthèse en attente de faits sourcés.*"


def _has_budget(llm: Any) -> bool:
    for attr in ("remaining_calls", "remaining_tokens"):
        fn = getattr(llm, attr, None)
        if callable(fn) and cast(Callable[[], int], fn)() <= 0:
            return False
    return True


def synthesize_grounded_prose(
    llm: LlmPort | None, context: dict[str, Any], *, max_tokens: int = 600
) -> str:
    """Generate grounded LLM prose from ``context``, falling back deterministically."""
    fallback = deterministic_prose(context)
    facts: list[str] = context.get("facts") or []
    attrs: dict[str, Any] = context.get("attributes") or {}
    if llm is None or (not facts and not attrs) or not _has_budget(llm):
        return fallback
    attr_lines = "\n".join(f"- {k}: {v}" for k, v in sorted(attrs.items())) or "—"
    fact_lines = "\n".join(f"- {f}" for f in facts) or "—"
    user_prompt = (
        f"Sujet : {context.get('subject', '')} ({context.get('domain', 'entité')})\n"
        f"Attributs :\n{attr_lines}\n\nFaits sourcés :\n{fact_lines}"
    )
    try:
        resp = llm.generate(
            LlmRequest(
                prompt=user_prompt,
                system_prompt=_PROSE_SYSTEM,
                max_tokens=max_tokens,
            )
        )
        text = strip_reasoning(resp.text)
        if not text or text.startswith(("{", "[", "```json")):
            return fallback
        return text
    except Exception:  # noqa: BLE001
        logger.warning("Grounded prose fallback used for %s", context.get("subject"))
        return fallback


def inject_llm_narrative(
    body: str, llm: LlmPort | None, context: dict[str, Any] | None
) -> str:
    """Replace ``NARRATIVE_TOKEN`` in ``body`` with grounded prose."""
    if NARRATIVE_TOKEN not in body:
        return body
    if not context:
        return body.replace(NARRATIVE_TOKEN, "*Aucun fait disponible.*")
    prose = synthesize_grounded_prose(llm, context)
    return body.replace(NARRATIVE_TOKEN, prose)
