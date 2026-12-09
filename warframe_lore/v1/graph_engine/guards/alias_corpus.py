"""Corpus-wide frequency index used to reject aliases that overreach their term."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ...scraper.semantic.models import canonical_key
from ..models import SourceExcerpt


def _phrase_pattern(key: str) -> re.Pattern[str]:
    return re.compile(rf"(?:^|\s){re.escape(key)}(?:\s|$)")


@dataclass(slots=True)
class AliasCorpusIndex:
    """Per-document canonical text and title ownership for alias admissibility."""

    documents: dict[str, str]
    title_documents: dict[str, tuple[str, ...]]
    _frequency: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_sources(cls, sources: dict[str, SourceExcerpt]) -> AliasCorpusIndex:
        """Group source excerpts by document and index their canonical titles."""
        parts: dict[str, list[str]] = {}
        titles: dict[str, list[str]] = {}
        for chunk_id, excerpt in sources.items():
            doc_key = chunk_id.split("::", 1)[0] or excerpt.url or chunk_id
            parts.setdefault(doc_key, []).append(excerpt.text)
            title_key = canonical_key(excerpt.document_title)
            if not title_key:
                continue
            owners = titles.setdefault(title_key, [])
            if doc_key not in owners:
                owners.append(doc_key)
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
        """True when ``alias`` titles a document that never mentions the entity."""
        alias_key = canonical_key(alias)
        host_docs = self.title_documents.get(alias_key)
        if not host_docs:
            return False
        entity_key = canonical_key(entity_name)
        if not entity_key:
            return True
        pattern = _phrase_pattern(entity_key)
        return not any(
            pattern.search(self.documents.get(doc, "")) for doc in host_docs
        )
