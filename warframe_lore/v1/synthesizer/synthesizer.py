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
from .grimoire.archive_callouts import inject_enrichment_blocks, plan_digest_and_match
from .grimoire.deep_rag_writer import DeepRagSectionWriter
from .grimoire.dialogue_plans import unmatched_dialogue_plans
from .manifest import (
    content_hash,
    is_locked,
    load_manifest,
    prune_stale_notes,
    save_manifest,
)
from .planning import NotePlan, build_plans, dedupe_note_plans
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
        fallback_persona = str(blueprint.styles.get("narrator_persona") or "")
        self.narrator_persona = narrator_persona or fallback_persona

    def _write_plan(
        self, plan: NotePlan, digest: str, graph: KnowledgeGraph,
        prefetched: str | None, deep_writer: DeepRagSectionWriter | None,
    ) -> None:
        if plan.relative_path.endswith(".canvas"):
            self.exporter.write_note(plan.relative_path, plan.body)
            return
        refs, prose = plan.referenced_sources, prefetched
        n_ctx, names = plan.narrative_context, plan.search_names
        if prose is None and deep_writer is not None and n_ctx:
            etype = plan.entity_type or "concept"
            prose = deep_writer.synthesize_entity_sections(
                etype, names, n_ctx, referenced_sources=refs
            )
        rendered = inject_llm_narrative(plan.body, None, n_ctx, prefetched=prose)
        rendered = inject_enrichment_blocks(
            rendered, names, self.retriever, referenced_sources=refs
        )
        bp = self.blueprint
        body = (
            autolink(
                rendered, graph.entities.values(), plan.self_name,
                stopwords=bp.linker_stopwords | bp.alias_stopwords,
                case_sensitive_max_len=bp.linker_case_sensitive_max_len,
            )
            if plan.apply_autolink else rendered
        )
        fm = render_frontmatter(
            {"locked": False, **plan.fields, "content_hash": digest}
        )
        self.exporter.write_note(plan.relative_path, f"{fm}\n{body}")

    def synthesize(
        self, graph: KnowledgeGraph, *,
        on_progress: Callable[[int, int], None] | None = None,
        stop_event: Event | None = None,
    ) -> SynthesisReport:
        """Write every changed note in fast_batch or deep_rag mode."""
        report, manifest = SynthesisReport(), load_manifest(self.exporter)
        new_manifest: dict[str, str] = {}
        to_write: list[tuple[NotePlan, str]] = []
        base = build_plans(graph, self.blueprint)
        extra = unmatched_dialogue_plans(base, self.retriever, self.blueprint)
        plans = dedupe_note_plans([*base, *extra])
        for plan in plans:
            rel, prev_h = plan.relative_path, manifest.get(plan.relative_path, "")
            digest, same = plan_digest_and_match(
                content_hash(plan.payload), plan.search_names, self.depth_mode,
                self.retriever, prev_h, referenced_sources=plan.referenced_sources,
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
        prune_stale_notes(self.exporter, manifest, {p.relative_path for p in plans})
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
        items = [(p.relative_path, p.narrative_context) for p, _d in to_write
                 if NARRATIVE_TOKEN in p.body and p.narrative_context]
        pref = prefetch_batched_narratives(items, use_llm, max_workers=self.max_workers)
        return pref, None
