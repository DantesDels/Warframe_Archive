"""ObsidianSynthesizer: dual-speed (fast_batch / deep_rag) Vault synthesis."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Event

from ..blueprint import Blueprint
from ..graph_engine.graph import KnowledgeGraph
from ..modalities.archive_store import RawArchiveStore
from ..modalities.retriever import RawArchiveRetriever
from ..scraper.ports.outbound.llm import LlmPort
from .autolink import autolink
from .domains import NARRATIVE_TOKEN, inject_llm_narrative, prefetch_batched_narratives
from .frontmatter import render_frontmatter
from .grimoire.archive_callouts import (
    inject_enrichment_blocks,
    plan_digest_and_match,
)
from .grimoire.deep_rag_writer import DeepRagSectionWriter
from .manifest import content_hash, is_locked, load_manifest, save_manifest
from .planning import NotePlan, build_plans
from .ports import VaultExporterPort


@dataclass(slots=True)
class SynthesisReport:
    """Outcome of one synthesis pass, per protection category."""

    written: list[str] = field(default_factory=list)
    up_to_date: list[str] = field(default_factory=list)
    locked: list[str] = field(default_factory=list)


class ObsidianSynthesizer:
    """Render the knowledge graph + modal archives into an Obsidian vault."""

    def __init__(
        self, blueprint: Blueprint, exporter: VaultExporterPort, *,
        llm: LlmPort | None = None, max_workers: int = 1,
        depth_mode: str = "fast_batch", archive_store: RawArchiveStore | None = None,
        narrator_persona: str = "",
    ) -> None:
        self.blueprint, self.exporter, self.llm = blueprint, exporter, llm
        self.max_workers, self.depth_mode = max(1, max_workers), depth_mode
        self.retriever = RawArchiveRetriever(archive_store) if archive_store else None
        self.narrator_persona = narrator_persona or str(
            blueprint.styles.get("narrator_persona") or ""
        )

    def _write_plan(
        self, plan: NotePlan, digest: str, graph: KnowledgeGraph,
        prefetched: str | None, deep_writer: DeepRagSectionWriter | None,
    ) -> None:
        if plan.relative_path.endswith(".canvas"):
            self.exporter.write_note(plan.relative_path, plan.body)
            return
        prose = prefetched
        if prose is None and deep_writer is not None and plan.narrative_context:
            prose = deep_writer.synthesize_entity_sections(
                plan.entity_type or "concept", plan.search_names, plan.narrative_context
            )
        rendered = inject_llm_narrative(
            plan.body, None, plan.narrative_context, prefetched=prose
        )
        rendered = inject_enrichment_blocks(rendered, plan.search_names, self.retriever)
        body = (
            autolink(rendered, graph.entities.values(), plan.self_name)
            if plan.apply_autolink
            else rendered
        )
        fields = {"locked": False, **plan.fields, "content_hash": digest}
        self.exporter.write_note(
            plan.relative_path, render_frontmatter(fields) + "\n" + body
        )

    def synthesize(
        self,
        graph: KnowledgeGraph,
        *,
        on_progress: Callable[[int, int], None] | None = None,
        stop_event: Event | None = None,
    ) -> SynthesisReport:
        """Write every changed note in fast_batch or deep_rag mode."""
        report, manifest = SynthesisReport(), load_manifest(self.exporter)
        new_manifest: dict[str, str] = {}
        to_write: list[tuple[NotePlan, str]] = []
        for plan in build_plans(graph, self.blueprint):
            rel, prev_h = plan.relative_path, manifest.get(plan.relative_path, "")
            digest, same = plan_digest_and_match(
                content_hash(plan.payload), plan.search_names,
                self.depth_mode, self.retriever, prev_h,
            )
            existing = self.exporter.read_note(rel)
            if existing is not None and is_locked(existing):
                report.locked.append(rel)
                if prev_h:
                    new_manifest[rel] = prev_h
            elif existing is not None and same:
                report.up_to_date.append(rel)
                new_manifest[rel] = prev_h
            else:
                to_write.append((plan, digest))
        use_llm = None if (stop_event and stop_event.is_set()) else self.llm
        prefetched, deep_writer = self._prepare_writers(to_write, use_llm)
        for idx, (plan, digest) in enumerate(to_write, start=1):
            if on_progress is not None:
                on_progress(idx, len(to_write))
            self._write_plan(
                plan, digest, graph, prefetched.get(plan.relative_path), deep_writer
            )
            new_manifest[plan.relative_path] = digest
            report.written.append(plan.relative_path)
        save_manifest(self.exporter, new_manifest)
        return report

    def _prepare_writers(
        self, to_write: list[tuple[NotePlan, str]], use_llm: LlmPort | None
    ) -> tuple[dict[str, str], DeepRagSectionWriter | None]:
        if self.depth_mode == "deep_rag":
            return {}, DeepRagSectionWriter(
                use_llm, self.retriever,
                narrator_persona=self.narrator_persona, max_workers=self.max_workers,
            )
        items = [
            (p.relative_path, p.narrative_context)
            for p, _d in to_write
            if NARRATIVE_TOKEN in p.body and p.narrative_context
        ]
        pref = prefetch_batched_narratives(items, use_llm, max_workers=self.max_workers)
        return pref, None
