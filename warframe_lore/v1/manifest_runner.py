"""End-to-end runner executing a declarative UniverseManifest across all 4 bricks."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .blueprint import Blueprint, load_default_blueprint
from .graph_engine.graph import KnowledgeGraph
from .manifest_models import UniverseManifest
from .manifest_sources import collect_web_sources, ingest_structured_sources
from .modalities.archive_store import RawArchiveStore
from .run_defaults import DEFAULT_BATCH_SIZE
from .scraper.adapters.outbound.llm.endpoint_probe import detect_parallel_slots
from .scraper.adapters.outbound.llm.openai_compat import (
    LlmBudget,
    OpenAiCompatLlmAdapter,
)
from .scraper.ports.outbound.llm import LlmPort
from .synthesis_runner import run_synthesis
from .synthesizer.synthesizer import SynthesisReport

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ManifestRunOutcome:
    """Summary returned after executing a UniverseManifest."""

    export_dir: Path
    vault_dir: Path
    mega_grimoire_path: Path | None
    graph: KnowledgeGraph
    synthesis: SynthesisReport
    archive_entries: int
    dialogue_graphs: int


def run_universe_manifest(
    manifest: UniverseManifest,
    *,
    work_dir: Path | None = None,
    export_dir: Path | None = None,
    llm_endpoint: str = "http://127.0.0.1:8080/v1",
    llm_model: str = "default",
    llm_api_key: str = "",
    llm_max_calls: int = 0,
    llm_max_tokens: int = 0,
    batch_size: int = DEFAULT_BATCH_SIZE,
    llm: LlmPort | None = None,
    http_client: Any = None,
    refresh: bool = False,
) -> ManifestRunOutcome:
    """Execute modal collection, Pass A GraphEngine, Pass B Vault & GrimoireCompiler."""
    w_dir = work_dir or (Path.cwd() / "warframe_lore" / "v1" / "data")
    w_dir.mkdir(parents=True, exist_ok=True)
    blueprint = _resolve_manifest_blueprint(manifest)
    logger.info(
        "Manifest run '%s': blueprint=%s sources=%d depth_mode=%s refresh=%s",
        manifest.universe_name, blueprint.name, len(manifest.sources),
        manifest.output.depth_mode, refresh,
    )
    run_dir = export_dir or collect_web_sources(
        manifest, w_dir, http_client, blueprint=blueprint, refresh=refresh
    )
    archive = RawArchiveStore.load_or_build(run_dir, blueprint=blueprint)
    ingest_structured_sources(manifest, archive, w_dir, blueprint=blueprint)
    archive.save()

    store_dir = run_dir / "synthese_ia" / "graph_store"
    workers = 1 if llm is not None else detect_parallel_slots(llm_endpoint)
    llm_port = llm or OpenAiCompatLlmAdapter(
        LlmBudget(
            enabled=True, endpoint=llm_endpoint, model=llm_model,
            max_calls=llm_max_calls, max_tokens=llm_max_tokens, api_key=llm_api_key,
        )
    )
    vault_dir = manifest.output.obsidian_vault
    run = run_synthesis(
        run_dir, blueprint, llm_port,
        store_dir=store_dir, vault_dir=vault_dir, archive=archive,
        universe_name=manifest.universe_name, batch_size=batch_size,
        max_workers=workers, depth_mode=manifest.output.depth_mode,
        narrator_persona=manifest.narrator_persona,
        grimoire_path=manifest.output.mega_grimoire,
    )
    return ManifestRunOutcome(
        export_dir=run.export_dir, vault_dir=run.vault_dir,
        mega_grimoire_path=run.grimoire_path, graph=run.graph,
        synthesis=run.synthesis, archive_entries=len(archive.entries),
        dialogue_graphs=len(archive.dialogue_graphs),
    )


def _resolve_manifest_blueprint(manifest: UniverseManifest) -> Blueprint:
    bp = manifest.blueprint_path
    if not bp:
        return load_default_blueprint()
    for base in (manifest.base_dir, Path.cwd()):
        cand = base / bp
        if cand.is_file():
            return load_default_blueprint(cand)
    return load_default_blueprint(bp)
