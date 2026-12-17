"""GraphEngine: incremental Map-Reduce orchestration over a run export."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Any

from ..blueprint import Blueprint
from ..scraper.ports.outbound.llm import LlmPort
from .analysis import analyze
from .consolidation import consolidate
from .documents import SourceChunk, load_chunks, load_document_titles, verify_manifest
from .extraction import extract_batch, group_context_batches
from .graph import KnowledgeGraph
from .models import ExtractedBatch
from .ports import GraphStorePort
from .triage import noise_policy_from_blueprint, triage_and_compact_chunks
from .triage.runtime import budget_exhausted, build_sources


class GraphEngine:
    """Map compacted lore digests through the LLM port, reduce and analyze."""

    def __init__(
        self,
        blueprint: Blueprint,
        llm: LlmPort,
        store: GraphStorePort,
        *,
        batch_size: int = 8,
        max_workers: int = 1,
    ) -> None:
        self.blueprint, self.llm, self.store = blueprint, llm, store
        self.batch_size, self.max_workers = max(1, batch_size), max(1, max_workers)

    def _cached_batch(
        self, chunk: SourceChunk, current: dict[str, str], manifest: dict[str, str]
    ) -> ExtractedBatch | None:
        if manifest.get(chunk.chunk_id) != current.get(chunk.chunk_id):
            return None
        c = self.store.load_extraction(chunk.chunk_id)
        if not c or any(current.get(i) != manifest.get(i) for i in c.chunk_ids):
            return None
        return c

    def run(
        self, export_dir: Path | str, *,
        on_progress: Callable[[int, int, int], None] | None = None,
        stop_event: Event | None = None, archive_store: Any = None,
    ) -> KnowledgeGraph:
        """Build or update the knowledge graph from one Scraper v1 export."""
        export_path = Path(export_dir)
        verify_manifest(export_path)
        raw_chunks, titles = load_chunks(export_path), load_document_titles(export_path)
        pol = noise_policy_from_blueprint(self.blueprint)
        triage = triage_and_compact_chunks(raw_chunks, titles, policy=pol)
        raw_h = {c.chunk_id: c.content_hash() for c in raw_chunks}
        current = {**raw_h, **{d.chunk_id: d.content_hash() for d in triage.digests}}
        batches, pending, ack = self._partition_chunks(
            triage.digests, current, self.store.load_manifest()
        )
        ack.update({s: current[s] for s in triage.skipped_ids if s in current})
        grouped = group_context_batches(pending, self.batch_size)
        ok, err = 0, 0
        for start in range(0, len(grouped), self.max_workers):
            if (stop_event and stop_event.is_set()) or budget_exhausted(self.llm):
                break
            win = grouped[start : start + self.max_workers]
            if on_progress is not None:
                ent_n = sum(len(b.entities) for b in batches)
                on_progress(start + 1, len(grouped), ent_n)
            for b_chunks, batch in zip(win, self._run_window(win), strict=True):
                if batch is None:
                    err += 1
                    continue
                ok += 1
                for ch in b_chunks:
                    self.store.save_extraction(ch.chunk_id, batch)
                    ack[ch.chunk_id] = current[ch.chunk_id]
                    for r in triage.represented_ids.get(ch.chunk_id, ()):
                        if r in current:
                            ack[r] = current[r]
                batches.append(batch)
            self.store.save_manifest(ack)
        if pending and ok == 0 and err > 0 and not batches:
            det = str(getattr(self.llm, "last_error", "") or "aucune réponse valide")
            msg = f"Échec complet de l'agent IA ({err} lot(s) en erreur) : {det}"
            raise RuntimeError(msg)
        src_map = build_sources(raw_chunks, triage.digests, titles, policy=pol)
        graph = consolidate(
            batches, src_map, self.blueprint, archive_store=archive_store
        )
        graph.analysis = analyze(graph)
        self.store.save_graph(graph)
        self.store.save_manifest(ack)
        return graph

    def _run_window(self, win: list[list[SourceChunk]]) -> list[ExtractedBatch | None]:
        if len(win) == 1 or self.max_workers <= 1:
            return [extract_batch(self.llm, self.blueprint, win[0])]
        with ThreadPoolExecutor(max_workers=len(win)) as pool:
            futs = [
                pool.submit(extract_batch, self.llm, self.blueprint, w) for w in win
            ]
            return [f.result() for f in futs]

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
