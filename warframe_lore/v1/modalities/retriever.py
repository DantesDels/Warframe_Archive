"""Strictly scoped archive & dialogue retriever (zero broad full-text fallback)."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from ..graph_engine.triage.filters import noise_policy_from_blueprint
from ..scraper.semantic.models import canonical_key
from .archive_store import RawArchiveEntry, RawArchiveStore
from .dialogue_models import DialogueConversation
from .retriever_rules import (
    AMBIGUOUS_ALIAS_KEYS,
    contains_exact_phrase,
    entry_subject_keys,
    strict_target_keys,
    strip_leading_article,
    title_matches,
    usable_entry_body,
)


class RawArchiveRetriever:
    """Strictly scoped entity-provenance and exact-title retriever for Pass B."""

    def __init__(self, store: RawArchiveStore, blueprint: Any = None) -> None:
        self.store = store
        self.policy = noise_policy_from_blueprint(blueprint)
        self._entry_title_keys = [entry_subject_keys(e.title) for e in store.entries]

    def retrieve_entries(
        self,
        names: list[str],
        *,
        modalities: tuple[str, ...] | None = None,
        top_k: int = 5,
        referenced_sources: Collection[str] | None = None,
        canonical_title_only: bool = False,
        require_subject_match: bool = False,
    ) -> list[RawArchiveEntry]:
        """Return archives strictly linked by GraphEngine source_id or subject title."""
        if not self.store.entries or not names:
            return []
        primary, strict_keys = strict_target_keys(names)
        refs = set(referenced_sources or ()) - {""}
        scored: list[tuple[float, int]] = []
        for idx, entry in enumerate(self.store.entries):
            if modalities and entry.modality not in modalities:
                continue
            clean_body = usable_entry_body(entry, self.policy)
            if not clean_body:
                continue
            full_t, base_t = self._entry_title_keys[idx]
            exact_base = bool(
                primary
                and (
                    base_t == primary
                    or strip_leading_article(base_t) == strip_leading_article(primary)
                )
            )
            if canonical_title_only:
                if primary and title_matches(full_t, base_t, primary, {primary}):
                    scored.append((12.0 if exact_base else 8.0, idx))
                continue
            doc_refs = {entry.entry_id, entry.url} - {""}
            by_ref = bool(refs and (doc_refs & refs))
            by_title = title_matches(full_t, base_t, primary, strict_keys)
            if not (by_ref or by_title):
                continue
            if require_subject_match and by_ref and not by_title and primary:
                if "/" in entry.title and not exact_base:
                    continue
                lead_key = canonical_key(clean_body[:1_500])
                needle = strip_leading_article(primary)
                if not (
                    contains_exact_phrase(lead_key, primary)
                    or (len(needle) >= 4 and contains_exact_phrase(lead_key, needle))
                ):
                    continue
            t_bonus = 12.0 if exact_base else (8.0 if by_title else 0.0)
            m_bonus = 2.0 if entry.modality == "primary_archive" else 0.0
            scored.append(((10.0 if by_ref else 0.0) + t_bonus + m_bonus, idx))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [self.store.entries[idx] for _sc, idx in scored[:top_k]]

    def retrieve_conversations(
        self,
        names: list[str],
        *,
        max_conversations: int = 6,
        referenced_sources: Collection[str] | None = None,
    ) -> list[DialogueConversation]:
        """Return normalized conversations strictly matching entity or provenance."""
        primary, strict_keys = strict_target_keys(names)
        if not primary and not strict_keys:
            return []
        refs = set(referenced_sources or ()) - {""}
        given = primary.split()[0] if primary and " " in primary else ""
        allow_given = len(given) >= 3 and given not in AMBIGUOUS_ALIAS_KEYS
        matched: list[DialogueConversation] = []
        for dg in self.store.dialogue_graphs:
            g_keys = {canonical_key(p) for p in [dg.title, *dg.participants] if p}
            g_hit = (
                bool({dg.source_id, dg.source_url} & refs)
                or bool(strict_keys & g_keys)
                or (allow_given and given in g_keys)
            )
            for convo in dg.conversations:
                c_keys = {
                    canonical_key(p) for p in [convo.title, *convo.participants] if p
                }
                if (
                    g_hit
                    or bool({convo.source_id, convo.source_url} & refs)
                    or bool(strict_keys & c_keys)
                    or (allow_given and given in c_keys)
                ):
                    matched.append(convo)
                    if len(matched) >= max_conversations:
                        return matched
        return matched
