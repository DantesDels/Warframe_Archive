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
from .manifest_models import load_universe_manifest
from .manifest_runner import run_universe_manifest
from .pipeline import UniversalPipelineRequest, run_universal_pipeline
from .run_defaults import DEFAULT_BATCH_SIZE, DEFAULT_DEPTH_MODE
from .scraper.adapters.outbound.llm.openai_compat import (
    LlmBudget,
    OpenAiCompatLlmAdapter,
)
from .scraper.storage import default_data_dir
from .synthesis_runner import run_synthesis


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
        "--depth-mode", choices=("fast_batch", "deep_rag"), default=DEFAULT_DEPTH_MODE
    )
    p.add_argument("--narrator-persona", default="")
    p.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    p.add_argument("--model", default="default")
    p.add_argument("--api-key", default="")
    p.add_argument("--max-calls", type=int, default=0)
    p.add_argument("--max-tokens", type=int, default=0)
    p.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    p.add_argument("--deterministic-prose", action="store_true")
    p.add_argument(
        "--refresh", action="store_true",
        help="Force a clean Stage 1 recollection (clear cache/incremental state).",
    )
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
            batch_size=args.batch_size, refresh=args.refresh,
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
                refresh=args.refresh,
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
    budget = LlmBudget(
        enabled=True, endpoint=args.endpoint, model=args.model,
        max_calls=args.max_calls, max_tokens=args.max_tokens, api_key=args.api_key,
    )
    llm = OpenAiCompatLlmAdapter(budget, api_key=args.api_key)
    run = run_synthesis(
        args.export_dir, blueprint, llm,
        store_dir=args.store_dir, vault_dir=args.vault_dir,
        universe_name=args.export_dir.parent.name, batch_size=args.batch_size,
        hybrid_prose=not args.deterministic_prose,
        depth_mode=args.depth_mode, narrator_persona=args.narrator_persona,
        grimoire_path=args.mega_grimoire,
    )
    print(
        f"Graphe : {len(run.graph.entities)} entités, "
        f"{len(run.graph.relations)} relations. "
        f"Vault : {len(run.synthesis.written)} notes écrites, "
        f"{len(run.synthesis.up_to_date)} à jour, "
        f"{len(run.synthesis.locked)} verrouillées."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
