"""End-to-end runner executing a declarative UniverseManifest across all 4 bricks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .blueprint import Blueprint, load_default_blueprint
from .graph_engine.engine import GraphEngine
from .graph_engine.graph import KnowledgeGraph
from .graph_engine.json_store import JsonGraphStore
from .manifest_models import UniverseManifest
from .manifest_sources import collect_web_sources, ingest_structured_sources
from .modalities.archive_store import RawArchiveStore
from .scraper.adapters.outbound.llm.endpoint_probe import detect_parallel_slots
from .scraper.adapters.outbound.llm.openai_compat import (
    LlmBudget,
    OpenAiCompatLlmAdapter,
)
from .scraper.ports.outbound.llm import LlmPort
from .synthesizer.grimoire.compiler import GrimoireCompiler
from .synthesizer.synthesizer import ObsidianSynthesizer, SynthesisReport
from .synthesizer.vault import ObsidianVaultExporter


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
    batch_size: int = 12,
    llm: LlmPort | None = None,
    http_client: Any = None,
) -> ManifestRunOutcome:
    """Execute modal collection, Pass A GraphEngine, Pass B Vault & GrimoireCompiler."""
    w_dir = work_dir or (Path.cwd() / "warframe_lore" / "v1" / "data")
    w_dir.mkdir(parents=True, exist_ok=True)
    blueprint = _resolve_manifest_blueprint(manifest)
    run_dir = export_dir or collect_web_sources(manifest, w_dir, http_client)
    archive = RawArchiveStore.load_or_build(run_dir)
    ingest_structured_sources(manifest, archive, w_dir)
    archive.save()

    store_dir = run_dir / "synthese_ia" / "graph_store"
    workers = 1 if llm is not None else detect_parallel_slots(llm_endpoint)
    llm_port = llm or OpenAiCompatLlmAdapter(
        LlmBudget(
            enabled=True, endpoint=llm_endpoint, model=llm_model,
            max_calls=llm_max_calls, max_tokens=llm_max_tokens, api_key=llm_api_key,
        )
    )
    graph = GraphEngine(
        blueprint, llm_port, JsonGraphStore(store_dir),
        batch_size=batch_size, max_workers=workers,
    ).run(run_dir)

    vault_dir = manifest.output.obsidian_vault
    report = ObsidianSynthesizer(
        blueprint,
        ObsidianVaultExporter(vault_dir),
        llm=llm_port,
        max_workers=workers,
        depth_mode=manifest.output.depth_mode,
        archive_store=archive,
        narrator_persona=manifest.narrator_persona,
    ).synthesize(graph)

    grimoire_path: Path | None = None
    if manifest.output.mega_grimoire is not None:
        grimoire_path = GrimoireCompiler(blueprint).compile_vault(
            vault_dir,
            manifest.output.mega_grimoire,
            universe_name=manifest.universe_name,
            narrator_persona=manifest.narrator_persona,
        )
    return ManifestRunOutcome(
        export_dir=run_dir, vault_dir=vault_dir, mega_grimoire_path=grimoire_path,
        graph=graph, synthesis=report, archive_entries=len(archive.entries),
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
