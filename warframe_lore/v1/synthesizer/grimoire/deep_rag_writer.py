"""Pass B deep_rag section-by-section writer grounded on RawArchiveStore."""

from __future__ import annotations

import logging
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ...graph_engine.parsing import strip_reasoning
from ...modalities.retriever import RawArchiveRetriever
from ...scraper.ports.outbound.llm import LlmPort, LlmRequest
from ..domains.batch_prose import has_llm_budget
from .rag_dossier import build_rag_dossier, deterministic_deep_fallback

logger = logging.getLogger(__name__)

_DEFAULT_PERSONA = (
    "Narrateur omniscient, chronique encyclopédique rigoureuse et immersive, français."
)
_SECTION_AGENDAS: dict[str, tuple[tuple[str, str], ...]] = {
    "character": (
        ("Origines et identité", "origines, nature, titres et place dans l'univers"),
        ("Chronique biographique", "parcours complet du début jusqu'à l'état connu"),
        (
            "Psychologie et évolution",
            "caractère, dilemmes, motivations et métamorphoses",
        ),
        ("Actes majeurs et mineurs", "interventions décisives et actions secondaires"),
    ),
    "faction": (
        ("Genèse et organisation", "fondation, hiérarchie et territoire"),
        ("Doctrine et objectifs", "idéologie, philosophie et ambitions"),
        ("Alliances et conflits", "rapports de force avec les autres puissances"),
    ),
    "arc": (
        ("Contexte et prélude", "situation initiale et déclencheurs"),
        ("Déroulement intégral", "étapes narratives, révélations et affrontements"),
        ("Dénouement et héritage", "conséquences durables sur l'univers"),
    ),
    "event": (
        ("Causes et forces en présence", "origine causale, acteurs et factions"),
        ("Déroulement et répercussions", "chronique des faits et suites historiques"),
    ),
}
_DEFAULT_AGENDA: tuple[tuple[str, str], ...] = (
    ("Nature et fondements", "définition approfondie, origines et mécanismes"),
    ("Portée dans l'univers", "rôle historique, politique ou narratif"),
)


class DeepRagSectionWriter:
    """Author rich multi-section encyclopedic prose using BM25 primary archives."""

    def __init__(
        self,
        llm: LlmPort | None,
        retriever: RawArchiveRetriever | None,
        *,
        narrator_persona: str = "",
        max_deep_entities: int = 20,
        max_workers: int = 1,
    ) -> None:
        self.llm, self.retriever = llm, retriever
        self.persona = narrator_persona.strip() or _DEFAULT_PERSONA
        self.max_deep_entities = max(1, max_deep_entities)
        self.max_workers = max(1, max_workers)
        self._authored_count = 0

    def synthesize_entity_sections(
        self,
        entity_type: str,
        names: list[str],
        context: dict[str, Any],
        *,
        referenced_sources: Collection[str] | None = None,
    ) -> str:
        """Assemble RAG dossier and write section-by-section encyclopedic prose."""
        dossier = build_rag_dossier(
            self.retriever, names, context, referenced_sources=referenced_sources
        )
        if (
            self.llm is None
            or not dossier
            or self._authored_count >= self.max_deep_entities
            or not has_llm_budget(self.llm)
        ):
            return deterministic_deep_fallback(
                context, self.retriever, names, referenced_sources=referenced_sources
            )

        self._authored_count += 1
        agenda = _SECTION_AGENDAS.get(entity_type, _DEFAULT_AGENDA)
        subject = str(context.get("subject") or (names[0] if names else "Entité"))
        sys_prompt = (
            f"Rôle : {self.persona}\n"
            "Rédige la sous-section demandée en français soutenu (120 à 180 mots "
            "complets, terminés par un point final) à partir des SEULES sources "
            "fournies (graphe, archives verbatim, dialogues). Sans titre Markdown."
        )

        def _gen_one(item: tuple[str, str]) -> str:
            sec_title, sec_focus = item
            if self.llm is None or not has_llm_budget(self.llm):
                return ""
            prompt = (
                f"Sujet : {subject}\n"
                f"Sous-section à rédiger : {sec_title} ({sec_focus})\n\n{dossier}"
            )
            try:
                resp = self.llm.generate(
                    LlmRequest(prompt=prompt, system_prompt=sys_prompt, max_tokens=512)
                )
                prose = _trim_complete_sentence(strip_reasoning(resp.text).strip())
                if prose and not prose.startswith(("{", "```json")):
                    return f"### {sec_title}\n\n{prose}"
            except Exception:  # noqa: BLE001
                logger.warning(
                    "Deep RAG section failed for %s / %s", subject, sec_title
                )
            return ""

        if self.max_workers > 1 and len(agenda) > 1:
            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                blocks = [b for b in pool.map(_gen_one, agenda) if b]
        else:
            blocks = [b for item in agenda if (b := _gen_one(item))]
        if not blocks:
            return deterministic_deep_fallback(
                context, self.retriever, names, referenced_sources=referenced_sources
            )
        return "\n\n".join(blocks)


def _trim_complete_sentence(text: str) -> str:
    if not text or text[-1] in '.!?»")*':
        return text
    last = max(text.rfind(". "), text.rfind(".\n"), text.rfind("! "), text.rfind("? "))
    return text[: last + 1].strip() if last > len(text) // 3 else text + "."
