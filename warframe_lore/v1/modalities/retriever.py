"""Local BM25 + entity-key retriever over RawArchiveStore and DialogueGraphs."""

from __future__ import annotations

import math
import re
from collections import Counter

from ..scraper.semantic.models import canonical_key
from .archive_store import RawArchiveEntry, RawArchiveStore
from .dialogue_models import DialogueConversation

_TOKEN_RE = re.compile(r"[a-zA-ZÀ-ÖØ-öø-ÿ0-9]{3,}")


def _tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in _TOKEN_RE.findall(text)]


class RawArchiveRetriever:
    """Zero-dependency BM25 + entity-indexed retriever for Pass B deep_rag."""

    def __init__(self, store: RawArchiveStore) -> None:
        self.store = store
        self._doc_freqs: Counter[str] = Counter()
        self._term_counts: list[Counter[str]] = []
        self._doc_lens: list[int] = []
        self._by_subject: dict[str, list[int]] = {}
        for idx, entry in enumerate(store.entries):
            sample = f"{entry.title} {entry.category} {entry.text[:12_000]}"
            tokens = _tokenize(sample)
            counts = Counter(tokens)
            self._term_counts.append(counts)
            self._doc_lens.append(max(1, len(tokens)))
            for term in counts:
                self._doc_freqs[term] += 1
            for skey in entry.subject_keys:
                self._by_subject.setdefault(skey, []).append(idx)
        total = sum(self._doc_lens)
        self._avgdl = total / len(self._doc_lens) if self._doc_lens else 1.0

    def retrieve_entries(
        self,
        names: list[str],
        *,
        modalities: tuple[str, ...] | None = None,
        top_k: int = 5,
    ) -> list[RawArchiveEntry]:
        """Rank intact archive entries for ``names`` using BM25 + subject boost."""
        if not self.store.entries or not names:
            return []
        q_keys = {canonical_key(n) for n in names if canonical_key(n)}
        q_terms = _tokenize(" ".join(names))
        n_docs = len(self.store.entries)
        scored: list[tuple[float, int]] = []
        direct_hits = {
            idx for qk in q_keys for idx in self._by_subject.get(qk, ())
        }
        for idx, entry in enumerate(self.store.entries):
            if modalities and entry.modality not in modalities:
                continue
            score = 8.0 if idx in direct_hits else 0.0
            if entry.modality == "primary_archive":
                score *= 1.35
            counts = self._term_counts[idx]
            dl = self._doc_lens[idx]
            for term in q_terms:
                tf = counts.get(term, 0)
                if tf == 0:
                    continue
                df = self._doc_freqs.get(term, 0)
                idf = max(0.65, math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5)))
                denom = tf + 1.5 * (1.0 - 0.75 + 0.75 * dl / self._avgdl)
                score += idf * (tf * 2.5) / denom
            if score > 0.2:
                scored.append((score, idx))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [self.store.entries[idx] for _sc, idx in scored[:top_k]]

    def retrieve_conversations(
        self, names: list[str], *, max_conversations: int = 6
    ) -> list[DialogueConversation]:
        """Return normalized conversations involving any entity/alias in ``names``."""
        targets = {canonical_key(n) for n in names if canonical_key(n)}
        if not targets:
            return []
        matched: list[DialogueConversation] = []
        for graph in self.store.dialogue_graphs:
            g_keys = {canonical_key(p) for p in [graph.title, *graph.participants]}
            direct_graph = bool(targets & g_keys)
            for convo in graph.conversations:
                c_keys = {canonical_key(p) for p in [convo.title, *convo.participants]}
                if direct_graph or (targets & c_keys):
                    matched.append(convo)
                    if len(matched) >= max_conversations:
                        return matched
        return matched
