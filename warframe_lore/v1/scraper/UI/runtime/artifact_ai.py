"""Optional AI artifact passes (GraphRAG semantics, truth report) with stop/progress."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...observability.progress import ProgressReporter
from ...semantic.export import export_graphrag_bundle
from ...semantic.pipeline import extract_docs_semantics
from ...truth.export import export_truth_report
from ...truth.pipeline import analyze_docs_truth

# Bound optional artifact-time LLM enrichment so scraping finishes predictably;
# deep encyclopedic synthesis runs separately via the AI synthesis pipeline.
_ARTIFACT_LLM_CHUNKS_PER_DOC = 1
_ARTIFACT_LLM_MAX_SECONDS = 45.0


def run_ai_artifact_passes(
    out_dir: Path,
    universe: dict[str, Any],
    docs: list[dict[str, Any]],
    *,
    sources: list[dict[str, Any]] | None,
    reporter: ProgressReporter | None,
    should_stop: Callable[[], bool] | None,
    graph_rag_config: dict[str, Any] | None,
    graph_rag_enabled: bool = False,
    fact_check_config: dict[str, Any] | None,
    fact_check_enabled: bool = False,
    control: Any = None,
) -> list[Path]:
    """Run the enabled AI passes cooperatively so long analyses stay cancellable."""
    files: list[Path] = []
    uid = str(universe.get("id", ""))
    graph_rag_on = graph_rag_enabled or (
        isinstance(graph_rag_config, dict) and bool(graph_rag_config.get("enabled"))
    )
    if graph_rag_on:
        total = min(len(docs), 500)
        if reporter is not None and not (should_stop is not None and should_stop()):
            reporter.emit(
                "semantic",
                f"Analyse sémantique (GraphRAG) : 0/{total} documents...",
                current=0, total=total, percent=96,
            )
        bundle = extract_docs_semantics(
            docs, uid, llm_budget=graph_rag_config, should_stop=should_stop,
            on_progress=_semantic_progress(reporter), control=control,
            max_llm_chunks_per_doc=_ARTIFACT_LLM_CHUNKS_PER_DOC,
            max_llm_seconds=_ARTIFACT_LLM_MAX_SECONDS,
            on_llm_progress=_llm_progress(reporter),
        )
        files.extend(export_graphrag_bundle(out_dir / "graphrag", universe, bundle))
    fact_check_on = fact_check_enabled or (
        isinstance(fact_check_config, dict) and bool(fact_check_config.get("enabled"))
    )
    if fact_check_on and not (should_stop is not None and should_stop()):
        if reporter is not None:
            reporter.emit("truth", "Analyse vérité et conflits...", percent=99)
        report = analyze_docs_truth(
            docs, list(sources or []), uid, llm_budget=fact_check_config,
        )
        files.extend(export_truth_report(out_dir / "truth", universe, report))
    return files


def _llm_progress(
    reporter: ProgressReporter | None,
) -> Callable[[int, int, int], None] | None:
    if reporter is None:
        return None

    def callback(doc_idx: int, total: int, calls: int) -> None:
        percent = 96 + int(2 * doc_idx / max(total, 1))
        reporter.emit(
            "semantic",
            f"Analyse sémantique : doc {doc_idx}/{total} (enrichissement IA : {calls})",
            current=doc_idx, total=total, percent=percent,
        )

    return callback


def _semantic_progress(
    reporter: ProgressReporter | None,
) -> Callable[[int, int], None] | None:
    """Map per-document progress onto the 96-98% band without flooding UI logs."""
    if reporter is None:
        return None

    def callback(done: int, total: int) -> None:
        step = max(1, total // 20)
        if done != 1 and done != total and done % step != 0:
            return
        percent = 96 + int(2 * done / max(total, 1))
        reporter.emit(
            "semantic",
            f"Analyse sémantique : {done}/{total} documents",
            current=done,
            total=total,
            percent=percent,
        )

    return callback
