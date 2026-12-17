"""End-to-end universal pipeline: Scraper v1 -> GraphEngine -> ObsidianSynthesizer."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .blueprint import load_default_blueprint
from .graph_engine.graph import KnowledgeGraph
from .pipeline_stage1 import prepare_universe_sources, run_stage1_collection
from .run_defaults import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_CRAWL_DEPTH,
    DEFAULT_DEPTH_MODE,
    DEFAULT_MAX_PAGES_PER_SOURCE,
)
from .scraper.adapters.outbound.http.client import HttpClientAdapter
from .scraper.adapters.outbound.llm.openai_compat import (
    LlmBudget,
    OpenAiCompatLlmAdapter,
)
from .scraper.collect.cache import FetchCache
from .scraper.ports.outbound.llm import LlmPort
from .scraper.UI.workspace import WorkshopWorkspace
from .stage1_refresh import filter_signature
from .synthesis_runner import run_synthesis
from .synthesizer.synthesizer import SynthesisReport

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class UniversalPipelineRequest:
    """Universe-agnostic execution parameters for all 4 pipeline stages."""

    universe_name: str
    work_dir: Path
    vault_dir: Path
    seed_urls: list[str] = field(default_factory=list)
    blueprint_path: Path | None = None
    auto_discover: bool = True
    allowed_languages: tuple[str, ...] = ("en", "fr")
    max_pages_per_source: int = DEFAULT_MAX_PAGES_PER_SOURCE
    max_depth: int = DEFAULT_CRAWL_DEPTH
    batch_size: int = DEFAULT_BATCH_SIZE
    hybrid_prose: bool = True
    depth_mode: str = DEFAULT_DEPTH_MODE
    narrator_persona: str = ""
    mega_grimoire_path: Path | None = None
    refresh: bool = False
    llm_endpoint: str = "http://127.0.0.1:8080/v1"
    llm_model: str = "default"
    llm_api_key: str = ""
    llm_max_calls: int = 0
    llm_max_tokens: int = 0


@dataclass(slots=True)
class UniversalPipelineResult:
    """Outputs of a complete 4-stage pipeline run."""

    export_dir: Path
    store_dir: Path
    vault_dir: Path
    collected_documents: int
    graph: KnowledgeGraph
    synthesis: SynthesisReport
    mega_grimoire_path: Path | None = None


def run_universal_pipeline(
    req: UniversalPipelineRequest,
    *,
    http_client: Any = None,
    llm: LlmPort | None = None,
) -> UniversalPipelineResult:
    """Execute Stage 1 (collect), Stage 2 (GraphEngine) and Stages 3-4 (Vault)."""
    req.work_dir.mkdir(parents=True, exist_ok=True)
    ws = WorkshopWorkspace(path=req.work_dir / "workspace.json")
    target = req.universe_name.casefold()
    uni = next(
        (u for u in ws.universes() if u["name"].casefold() == target),
        None,
    ) or ws.create(req.universe_name)
    uid = str(uni["id"])
    client = http_client or HttpClientAdapter(cache=FetchCache(req.work_dir / "cache"))
    blueprint = load_default_blueprint(req.blueprint_path)
    prepare_universe_sources(
        ws, uni, req.seed_urls, req.auto_discover, req.allowed_languages, client
    )
    export_dir, doc_count = run_stage1_collection(
        ws, uni, req.work_dir, req.allowed_languages,
        req.max_pages_per_source, req.max_depth, client,
        refresh=req.refresh, filter_signature=filter_signature(blueprint),
    )
    llm_port = llm or _build_llm(req)
    run = run_synthesis(
        export_dir, blueprint, llm_port,
        store_dir=req.work_dir / "graph_store" / uid, vault_dir=req.vault_dir,
        universe_name=req.universe_name, batch_size=req.batch_size,
        hybrid_prose=req.hybrid_prose, depth_mode=req.depth_mode,
        narrator_persona=req.narrator_persona,
        grimoire_path=req.mega_grimoire_path,
    )
    return UniversalPipelineResult(
        export_dir=export_dir,
        store_dir=run.store_dir,
        vault_dir=run.vault_dir,
        collected_documents=doc_count,
        graph=run.graph,
        synthesis=run.synthesis,
        mega_grimoire_path=run.grimoire_path,
    )


def _build_llm(req: UniversalPipelineRequest) -> LlmPort:
    budget = LlmBudget(
        enabled=True,
        endpoint=req.llm_endpoint,
        model=req.llm_model,
        max_calls=req.llm_max_calls,
        max_tokens=req.llm_max_tokens,
        api_key=req.llm_api_key,
    )
    return OpenAiCompatLlmAdapter(budget, api_key=req.llm_api_key)
