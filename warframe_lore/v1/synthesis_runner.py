"""Single synthesis orchestrator shared by the UI, the CLI and the frozen binary."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any

from .blueprint import Blueprint
from .graph_engine.engine import GraphEngine
from .graph_engine.graph import KnowledgeGraph
from .graph_engine.json_store import JsonGraphStore
from .modalities.archive_store import RawArchiveStore
from .run_defaults import DEFAULT_BATCH_SIZE, DEFAULT_DEPTH_MODE
from .synthesizer.grimoire.compiler import GrimoireCompiler
from .synthesizer.synthesizer import ObsidianSynthesizer, SynthesisReport
from .synthesizer.vault import ObsidianVaultExporter

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int, int], None]
StatusCallback = Callable[[str], None]


@dataclass(slots=True)
class SynthesisRun:
    """Everything produced by Stages 2-4 for one export directory."""

    export_dir: Path
    store_dir: Path
    vault_dir: Path
    graph: KnowledgeGraph
    synthesis: SynthesisReport
    archive: RawArchiveStore
    grimoire_path: Path | None = None


def run_synthesis(
    export_dir: Path | str,
    blueprint: Blueprint,
    llm: Any,
    *,
    store_dir: Path | None = None,
    vault_dir: Path | None = None,
    archive: RawArchiveStore | None = None,
    universe_name: str = "",
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_workers: int = 1,
    hybrid_prose: bool = True,
    depth_mode: str = DEFAULT_DEPTH_MODE,
    narrator_persona: str = "",
    grimoire_path: Path | None = None,
    workspace: Any = None,
    universe_id: str = "",
    on_progress: ProgressCallback | None = None,
    on_stage_status: StatusCallback | None = None,
    stop_event: Event | None = None,
) -> SynthesisRun:
    """Run GraphEngine, Vault synthesis, Grimoire compilation and truth arbitration."""
    root = Path(export_dir)
    logger.info(
        "Synthesis '%s': blueprint=%s batch_size=%d depth_mode=%s hybrid_prose=%s "
        "content_filters=%s",
        universe_name or root.parent.name, blueprint.name, batch_size, depth_mode,
        hybrid_prose,
        {key: len(vals) for key, vals in blueprint.content_filters.items()},
    )
    store = (
        Path(store_dir) if store_dir is not None
        else root / "synthese_ia" / "graph_store"
    )
    vault = (
        Path(vault_dir) if vault_dir is not None
        else root / "synthese_ia" / "vault"
    )
    archive_store = archive or RawArchiveStore.load_or_build(
        root, blueprint=blueprint
    )
    graph = GraphEngine(
        blueprint, llm, JsonGraphStore(store),
        batch_size=batch_size, max_workers=max_workers,
    ).run(
        root, on_progress=on_progress, stop_event=stop_event,
        archive_store=archive_store,
    )
    synth_cb = (
        (lambda done, total: on_stage_status(f"Vault : {done}/{total} fiches…"))
        if on_stage_status is not None else None
    )
    report = ObsidianSynthesizer(
        blueprint, ObsidianVaultExporter(vault),
        llm=llm if hybrid_prose else None, max_workers=max_workers,
        depth_mode=depth_mode, archive_store=archive_store,
        narrator_persona=narrator_persona,
    ).synthesize(graph, on_progress=synth_cb, stop_event=stop_event)
    stopped = stop_event is not None and stop_event.is_set()
    compiled: Path | None = None
    if grimoire_path is not None and not stopped:
        compiled = GrimoireCompiler(blueprint).compile_vault(
            vault, grimoire_path,
            universe_name=universe_name or root.parent.name,
            narrator_persona=narrator_persona,
        )
    if workspace is not None and universe_id and not stopped:
        if on_stage_status is not None:
            on_stage_status("Arbitrage IA des conflits…")
        from .scraper.truth.pipeline import analyze_universe_truth

        analyze_universe_truth(
            workspace, universe_id, llm_adapter=llm, auto_resolve=True
        )
    return SynthesisRun(root, store, vault, graph, report, archive_store, compiled)
