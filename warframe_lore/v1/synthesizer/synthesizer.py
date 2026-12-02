"""ObsidianSynthesizer: hierarchical Micro/Meso/Macro vault synthesis.

Incrementality is driven by the content hash of each note's input
payload; a note whose existing frontmatter carries ``locked: true`` is
never overwritten, whatever changed upstream.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Event

from ..blueprint import Blueprint
from ..graph_engine.graph import KnowledgeGraph
from ..scraper.ports.outbound.llm import LlmPort
from .autolink import autolink
from .domains import inject_llm_narrative
from .frontmatter import render_frontmatter
from .manifest import content_hash, is_locked, load_manifest, save_manifest
from .planning import NotePlan, build_plans
from .ports import VaultExporterPort

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SynthesisReport:
    """Outcome of one synthesis pass, per protection category."""

    written: list[str] = field(default_factory=list)
    up_to_date: list[str] = field(default_factory=list)
    locked: list[str] = field(default_factory=list)


class ObsidianSynthesizer:
    """Render the knowledge graph into an incrementally synced vault."""

    def __init__(
        self,
        blueprint: Blueprint,
        exporter: VaultExporterPort,
        *,
        llm: LlmPort | None = None,
    ) -> None:
        self.blueprint = blueprint
        self.exporter = exporter
        self.llm = llm

    def _write_plan(
        self,
        plan: NotePlan,
        digest: str,
        graph: KnowledgeGraph,
        active_llm: LlmPort | None,
    ) -> None:
        if plan.relative_path.endswith(".canvas"):
            self.exporter.write_note(plan.relative_path, plan.body)
            return
        rendered = inject_llm_narrative(plan.body, active_llm, plan.narrative_context)
        body = (
            autolink(rendered, graph.entities.values(), plan.self_name)
            if plan.apply_autolink
            else rendered
        )
        fields = dict(plan.fields)
        fields["content_hash"] = digest
        fields.setdefault("locked", False)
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
        """Write every changed note, skipping up-to-date and locked ones."""
        report = SynthesisReport()
        manifest = load_manifest(self.exporter)
        new_manifest: dict[str, str] = {}
        plans = build_plans(graph, self.blueprint)
        total = len(plans)
        for idx, plan in enumerate(plans, start=1):
            digest = content_hash(plan.payload)
            existing = self.exporter.read_note(plan.relative_path)
            if existing is not None and is_locked(existing):
                report.locked.append(plan.relative_path)
                if plan.relative_path in manifest:
                    new_manifest[plan.relative_path] = manifest[plan.relative_path]
                continue
            if existing is not None and manifest.get(plan.relative_path) == digest:
                report.up_to_date.append(plan.relative_path)
                new_manifest[plan.relative_path] = digest
                continue
            if on_progress is not None:
                on_progress(idx, total)
            use_llm = (
                None
                if (stop_event is not None and stop_event.is_set())
                else self.llm
            )
            self._write_plan(plan, digest, graph, use_llm)
            new_manifest[plan.relative_path] = digest
            report.written.append(plan.relative_path)
        save_manifest(self.exporter, new_manifest)
        return report
