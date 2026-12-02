"""Unified CLI for the universal 4-stage pipeline or downstream stages.

Usage:
    # Stages 2-4 on an existing Scraper v1 export directory:
    python -m warframe_lore.v1.aval_cli --export-dir <run dir> \\
        --store-dir <graph dir> --vault-dir <vault> --model <llm>

    # Full Stages 1-4 from universe name + optional seed URLs:
    python -m warframe_lore.v1.aval_cli --universe "Aethelgard" \\
        --seed https://en.wikipedia.org/wiki/Example \\
        --work-dir <work> --vault-dir <vault> --model <llm>
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .blueprint import load_default_blueprint
from .graph_engine.engine import GraphEngine
from .graph_engine.json_store import JsonGraphStore
from .pipeline import UniversalPipelineRequest, run_universal_pipeline
from .scraper.adapters.outbound.llm.openai_compat import (
    LlmBudget,
    OpenAiCompatLlmAdapter,
)
from .scraper.storage import default_data_dir
from .synthesizer.synthesizer import ObsidianSynthesizer
from .synthesizer.vault import ObsidianVaultExporter


def main(argv: list[str] | None = None) -> int:
    """Execute either the full 4-stage pipeline or downstream stages 2-4."""
    parser = argparse.ArgumentParser(
        description="Pipeline universel : Scraper v1 -> GraphEngine -> Obsidian Vault."
    )
    parser.add_argument(
        "--universe", default="", help="Universe name (runs Stages 1-4)"
    )
    parser.add_argument(
        "--seed", action="append", default=[], help="Seed URL (repeatable)"
    )
    parser.add_argument("--work-dir", type=Path, default=default_data_dir())
    parser.add_argument("--export-dir", type=Path, default=None)
    parser.add_argument("--blueprint", type=Path, default=None)
    parser.add_argument("--store-dir", type=Path, default=None)
    parser.add_argument("--vault-dir", required=True, type=Path)
    parser.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    parser.add_argument("--model", default="default")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--max-calls", type=int, default=0)
    parser.add_argument("--max-tokens", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--deterministic-prose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    if args.universe.strip():
        res = run_universal_pipeline(
            UniversalPipelineRequest(
                universe_name=args.universe.strip(),
                work_dir=args.work_dir,
                vault_dir=args.vault_dir,
                seed_urls=list(args.seed),
                blueprint_path=args.blueprint,
                batch_size=args.batch_size,
                hybrid_prose=not args.deterministic_prose,
                llm_endpoint=args.endpoint,
                llm_model=args.model,
                llm_api_key=args.api_key,
                llm_max_calls=args.max_calls,
                llm_max_tokens=args.max_tokens,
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
    blueprint = load_default_blueprint(args.blueprint)
    budget = LlmBudget(
        enabled=True,
        endpoint=args.endpoint,
        model=args.model,
        max_calls=args.max_calls,
        max_tokens=args.max_tokens,
        api_key=args.api_key,
    )
    llm = OpenAiCompatLlmAdapter(budget, api_key=args.api_key)
    graph = GraphEngine(
        blueprint, llm, JsonGraphStore(args.store_dir), batch_size=args.batch_size
    ).run(args.export_dir)
    synth_llm = None if args.deterministic_prose else llm
    report = ObsidianSynthesizer(
        blueprint, ObsidianVaultExporter(args.vault_dir), llm=synth_llm
    ).synthesize(graph)
    print(
        f"Graphe : {len(graph.entities)} entités, {len(graph.relations)} relations. "
        f"Vault : {len(report.written)} notes écrites, "
        f"{len(report.up_to_date)} à jour, {len(report.locked)} verrouillées."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
