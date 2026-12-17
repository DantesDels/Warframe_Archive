"""Corpus-wide frequency index used to reject aliases that overreach their term."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from ...scraper.semantic.models import canonical_key
from ..models import SourceExcerpt


def _phrase_pattern(key: str) -> re.Pattern[str]:
    return re.compile(rf"(?:^|\s){re.escape(key)}(?:\s|$)")


def _index_title(
    titles: dict[str, list[str]], raw_title: str, doc_key: str
) -> None:
    for surface in (raw_title, raw_title.split("/", 1)[0]):
        title_key = canonical_key(surface)
        if not title_key:
            continue
        owners = titles.setdefault(title_key, [])
        if doc_key not in owners:
            owners.append(doc_key)


@dataclass(slots=True)
class AliasCorpusIndex:
    """Per-document canonical text and title ownership for alias admissibility."""

    documents: dict[str, str]
    title_documents: dict[str, tuple[str, ...]]
    _frequency: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_sources(
        cls,
        sources: dict[str, SourceExcerpt],
        *,
        archive_entries: Iterable[Any] = (),
    ) -> AliasCorpusIndex:
        """Group source excerpts and archive entries by document and title."""
        parts: dict[str, list[str]] = {}
        titles: dict[str, list[str]] = {}
        for chunk_id, excerpt in sources.items():
            doc_key = chunk_id.split("::", 1)[0] or excerpt.url or chunk_id
            parts.setdefault(doc_key, []).append(excerpt.text)
            _index_title(titles, excerpt.document_title, doc_key)
        for entry in archive_entries:
            doc_key = str(getattr(entry, "entry_id", "") or getattr(entry, "url", ""))
            text = str(
                getattr(entry, "text", "") or getattr(entry, "content", "") or ""
            )
            title = str(getattr(entry, "title", "") or "")
            if doc_key and text:
                parts.setdefault(doc_key, []).append(text)
            if doc_key and title:
                _index_title(titles, title, doc_key)
        documents = {
            doc: canonical_key("\n".join(texts)) for doc, texts in parts.items()
        }
        return cls(documents, {k: tuple(v) for k, v in titles.items()})

    def document_frequency(self, surface: str) -> int:
        """Count documents containing ``surface`` as a whole-word phrase."""
        key = canonical_key(surface)
        if not key:
            return 0
        if key not in self._frequency:
            pattern = _phrase_pattern(key)
            self._frequency[key] = sum(
                1 for text in self.documents.values() if pattern.search(text)
            )
        return self._frequency[key]

    def is_foreign_document_title(self, alias: str, entity_name: str) -> bool:
        """True when ``alias`` titles another document distinct from ``entity_name``."""
        alias_key = canonical_key(alias)
        host_docs = self.title_documents.get(alias_key)
        if not host_docs:
            return False
        entity_key = canonical_key(entity_name)
        if not entity_key:
            return True
        if entity_key == alias_key or entity_key in alias_key:
            return False
        pattern = _phrase_pattern(entity_key)
        # Accept only if the host document introduces ``entity_name`` in its lead.
        return not any(
            pattern.search(self.documents.get(doc, "")[:240]) for doc in host_docs
        )

    def is_omnipresent_term(
        self, surface: str, *, min_ratio: float = 0.35, min_docs: int = 4
    ) -> bool:
        """True when ``surface`` appears across a dominant fraction of all docs."""
        total = len(self.documents)
        if total < min_docs:
            return False
        threshold = max(min_docs, int(total * min_ratio))
        return self.document_frequency(surface) >= threshold
