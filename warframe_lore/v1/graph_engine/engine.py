"""GraphEngine: incremental Map-Reduce orchestration over a run export."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any, cast

from ..blueprint import Blueprint
from ..scraper.ports.outbound.llm import LlmPort
from .analysis import analyze
from .consolidation import consolidate
from .documents import SourceChunk, load_chunks, load_document_titles, verify_manifest
from .extraction import extract_batch, group_context_batches
from .graph import KnowledgeGraph
from .models import ExtractedBatch, SourceExcerpt
from .ports import GraphStorePort

logger = logging.getLogger(__name__)


class GraphEngine:
    """Map chunks through the LLM port, reduce and analyze the graph."""

    def __init__(
        self,
        blueprint: Blueprint,
        llm: LlmPort,
        store: GraphStorePort,
        *,
        batch_size: int = 3,
    ) -> None:
        self.blueprint, self.llm, self.store = blueprint, llm, store
        self.batch_size = max(1, batch_size)

    def _cached_batch(
        self, chunk: SourceChunk, current: dict[str, str], manifest: dict[str, str]
    ) -> ExtractedBatch | None:
        if manifest.get(chunk.chunk_id) != current[chunk.chunk_id]:
            return None
        c = self.store.load_extraction(chunk.chunk_id)
        if not c or any(current.get(i) != manifest.get(i) for i in c.chunk_ids):
            return None
        return c

    def run(
        self,
        export_dir: Path | str,
        *,
        on_progress: Callable[[int, int, int], None] | None = None,
        stop_event: Event | None = None,
    ) -> KnowledgeGraph:
        """Build or update the knowledge graph from one Scraper v1 export."""
        export_path = Path(export_dir)
        verify_manifest(export_path)
        chunks, titles = load_chunks(export_path), load_document_titles(export_path)
        current = {c.chunk_id: c.content_hash() for c in chunks}
        batches, pending, ack = self._partition_chunks(
            chunks, current, self.store.load_manifest()
        )
        grouped = group_context_batches(pending, self.batch_size)
        succeeded, failed = 0, 0
        for idx, batch_chunks in enumerate(grouped, start=1):
            stopped = stop_event is not None and stop_event.is_set()
            if stopped or _budget_exhausted(self.llm):
                logger.info("Stopping Map phase at batch %d/%d", idx, len(grouped))
                break
            if on_progress is not None:
                on_progress(idx, len(grouped), sum(len(b.entities) for b in batches))
            batch = extract_batch(self.llm, self.blueprint, batch_chunks)
            if batch is None:
                failed += 1
                continue
            succeeded += 1
            for chunk in batch_chunks:
                self.store.save_extraction(chunk.chunk_id, batch)
                ack[chunk.chunk_id] = current[chunk.chunk_id]
            batches.append(batch)
            self.store.save_manifest(ack)
        if pending and succeeded == 0 and failed > 0 and not batches:
            detail = str(getattr(self.llm, "last_error", "") or "aucune réponse valide")
            raise RuntimeError(
                f"Échec complet de l'agent IA ({failed} lot(s) en erreur, 0 entité) : "
                f"{detail}"
            )
        sources = {
            c.chunk_id: SourceExcerpt(
                text=c.text,
                url=c.url,
                source_id=c.source_id,
                document_title=titles.get(c.document_id, c.document_id),
            )
            for c in chunks
        }
        graph = consolidate(batches, sources)
        graph.analysis = analyze(graph)
        self.store.save_graph(graph)
        self.store.save_manifest(ack)
        return graph

    def _partition_chunks(
        self,
        chunks: list[SourceChunk],
        current: dict[str, str],
        manifest: dict[str, str],
    ) -> tuple[list[ExtractedBatch], list[SourceChunk], dict[str, str]]:
        batches: list[ExtractedBatch] = []
        seen: set[tuple[str, ...]] = set()
        pending: list[SourceChunk] = []
        ack: dict[str, str] = {}
        for chunk in chunks:
            cached = self._cached_batch(chunk, current, manifest)
            if cached is None:
                pending.append(chunk)
                continue
            if (key := tuple(sorted(cached.chunk_ids))) not in seen:
                seen.add(key)
                batches.append(cached)
            ack[chunk.chunk_id] = current[chunk.chunk_id]
        return batches, pending, ack


def _budget_exhausted(llm: Any) -> bool:
    for attr in ("remaining_calls", "remaining_tokens"):
        fn = getattr(llm, attr, None)
        if callable(fn) and cast(Callable[[], int], fn)() <= 0:
            return True
    return False
