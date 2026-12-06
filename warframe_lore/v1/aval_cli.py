"""Unified CLI for the universal 4-stage pipeline, manifest or downstream stages.

Usage:
    # Declarative universe manifest (4-brick Grimoire + Obsidian Vault):
    python -m warframe_lore.v1.aval_cli --manifest manifests/universe.yaml

    # Stages 2-4 on an existing Scraper v1 export directory:
    python -m warframe_lore.v1.aval_cli --export-dir <run dir> \\
        --store-dir <graph dir> --vault-dir <vault> --model <llm>
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .blueprint import load_default_blueprint
from .graph_engine.engine import GraphEngine
from .graph_engine.json_store import JsonGraphStore
from .manifest_models import load_universe_manifest
from .manifest_runner import run_universe_manifest
from .modalities.archive_store import RawArchiveStore
from .pipeline import UniversalPipelineRequest, run_universal_pipeline
from .scraper.adapters.outbound.llm.openai_compat import (
    LlmBudget,
    OpenAiCompatLlmAdapter,
)
from .scraper.storage import default_data_dir
from .synthesizer.grimoire.compiler import GrimoireCompiler
from .synthesizer.synthesizer import ObsidianSynthesizer
from .synthesizer.vault import ObsidianVaultExporter


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Pipeline universel : Scraper -> GraphEngine -> Vault & Grimoire."
    )
    p.add_argument("--manifest", type=Path, default=None, help="Universe YAML manifest")
    p.add_argument("--universe", default="", help="Universe name (runs Stages 1-4)")
    p.add_argument("--seed", action="append", default=[], help="Seed URL (repeatable)")
    p.add_argument("--work-dir", type=Path, default=default_data_dir())
    p.add_argument("--export-dir", type=Path, default=None)
    p.add_argument("--blueprint", type=Path, default=None)
    p.add_argument("--store-dir", type=Path, default=None)
    p.add_argument("--vault-dir", type=Path, default=None)
    p.add_argument("--mega-grimoire", type=Path, default=None)
    p.add_argument(
        "--depth-mode", choices=("fast_batch", "deep_rag"), default="fast_batch"
    )
    p.add_argument("--narrator-persona", default="")
    p.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    p.add_argument("--model", default="default")
    p.add_argument("--api-key", default="")
    p.add_argument("--max-calls", type=int, default=0)
    p.add_argument("--max-tokens", type=int, default=0)
    p.add_argument("--batch-size", type=int, default=4)
    p.add_argument("--deterministic-prose", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    """Execute manifest mode, full 4-stage pipeline, or downstream stages 2-4."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    if args.manifest is not None:
        out = run_universe_manifest(
            load_universe_manifest(args.manifest),
            work_dir=args.work_dir, export_dir=args.export_dir,
            llm_endpoint=args.endpoint, llm_model=args.model, llm_api_key=args.api_key,
            llm_max_calls=args.max_calls, llm_max_tokens=args.max_tokens,
            batch_size=args.batch_size,
        )
        print(
            f"Graphe : {len(out.graph.entities)} entités, {len(out.graph.relations)} "
            f"relations | Vault : {len(out.synthesis.written)} écrites | "
            f"Grimoire : {out.mega_grimoire_path or '-'}"
        )
        return 0
    if args.vault_dir is None:
        parser.error("--vault-dir is required unless --manifest is supplied")
    if args.universe.strip():
        res = run_universal_pipeline(
            UniversalPipelineRequest(
                universe_name=args.universe.strip(), work_dir=args.work_dir,
                vault_dir=args.vault_dir, seed_urls=list(args.seed),
                blueprint_path=args.blueprint, batch_size=args.batch_size,
                hybrid_prose=not args.deterministic_prose, depth_mode=args.depth_mode,
                narrator_persona=args.narrator_persona,
                mega_grimoire_path=args.mega_grimoire, llm_endpoint=args.endpoint,
                llm_model=args.model, llm_api_key=args.api_key,
                llm_max_calls=args.max_calls, llm_max_tokens=args.max_tokens,
            )
        )
        g, r = res.graph, res.synthesis
        print(
            f"Docs : {res.collected_documents} | Graphe : {len(g.entities)} entités, "
            f"{len(g.relations)} relations | Vault : {len(r.written)} écrites."
        )
        return 0
    if args.export_dir is None or args.store_dir is None:
        parser.error("--export-dir and --store-dir are required without --universe")
    return _run_downstream(args)


def _run_downstream(args: argparse.Namespace) -> int:
    blueprint = load_default_blueprint(args.blueprint)
    archive = RawArchiveStore.load_or_build(args.export_dir)
    budget = LlmBudget(
        enabled=True, endpoint=args.endpoint, model=args.model,
        max_calls=args.max_calls, max_tokens=args.max_tokens, api_key=args.api_key,
    )
    llm = OpenAiCompatLlmAdapter(budget, api_key=args.api_key)
    graph = GraphEngine(
        blueprint, llm, JsonGraphStore(args.store_dir), batch_size=args.batch_size
    ).run(args.export_dir)
    report = ObsidianSynthesizer(
        blueprint, ObsidianVaultExporter(args.vault_dir),
        llm=None if args.deterministic_prose else llm,
        depth_mode=args.depth_mode, archive_store=archive,
        narrator_persona=args.narrator_persona,
    ).synthesize(graph)
    if args.mega_grimoire is not None:
        GrimoireCompiler(blueprint).compile_vault(
            args.vault_dir, args.mega_grimoire,
            universe_name=args.export_dir.parent.name,
            narrator_persona=args.narrator_persona,
        )
    print(
        f"Graphe : {len(graph.entities)} entités, {len(graph.relations)} relations. "
        f"Vault : {len(report.written)} notes écrites, "
        f"{len(report.up_to_date)} à jour, {len(report.locked)} verrouillées."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
