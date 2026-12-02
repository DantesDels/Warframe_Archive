"""Hybrid grounded LLM prose writer with deterministic zero-hallucination fallback."""

from __future__ import annotations

import logging
from typing import Any

from ...graph_engine.parsing import strip_reasoning
from ...scraper.ports.outbound.llm import LlmPort, LlmRequest

logger = logging.getLogger(__name__)
NARRATIVE_TOKEN = "<!-- LLM_NARRATIVE -->"

_SYNTHESIS_PROMPT = (
    "Tu rédiges une section encyclopédique factuelle en français sur « {subject} » "
    "({domain}). Utilise UNIQUEMENT les faits et attributs sourcés ci-dessous. "
    "Interdiction absolue d'inventer, d'extrapoler ou d'ajouter des méta-commentaires. "
    "Rédige 1 à 3 paragraphes fluides et précis, sans titre Markdown.\n\n"
    "Attributs :\n{attrs}\n\nFaits sourcés :\n{facts}"
)


def build_narrative_context(
    subject: str,
    domain: str,
    facts: list[str],
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the grounded context dict passed to ``inject_llm_narrative``."""
    clean_attrs = {
        str(k): v for k, v in (attributes or {}).items()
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


def synthesize_grounded_prose(
    llm: LlmPort | None, context: dict[str, Any], *, max_tokens: int = 600
) -> str:
    """Generate grounded LLM prose from ``context``, falling back deterministically."""
    fallback = deterministic_prose(context)
    facts: list[str] = context.get("facts") or []
    attrs: dict[str, Any] = context.get("attributes") or {}
    if llm is None or (not facts and not attrs):
        return fallback
    attr_lines = "\n".join(f"- {k}: {v}" for k, v in sorted(attrs.items())) or "—"
    fact_lines = "\n".join(f"- {f}" for f in facts) or "—"
    prompt = _SYNTHESIS_PROMPT.format(
        subject=context.get("subject", ""),
        domain=context.get("domain", "entité"),
        attrs=attr_lines,
        facts=fact_lines,
    )
    try:
        resp = llm.generate(LlmRequest(prompt=prompt, max_tokens=max_tokens))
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
