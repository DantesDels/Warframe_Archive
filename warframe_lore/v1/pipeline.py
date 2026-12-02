"""End-to-end universal pipeline: Scraper v1 -> GraphEngine -> ObsidianSynthesizer."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .blueprint import load_default_blueprint
from .graph_engine.engine import GraphEngine
from .graph_engine.graph import KnowledgeGraph
from .graph_engine.json_store import JsonGraphStore
from .pipeline_stage1 import prepare_universe_sources, run_stage1_collection
from .scraper.adapters.outbound.http.client import HttpClientAdapter
from .scraper.adapters.outbound.llm.openai_compat import (
    LlmBudget,
    OpenAiCompatLlmAdapter,
)
from .scraper.collect.cache import FetchCache
from .scraper.ports.outbound.llm import LlmPort
from .scraper.UI.workspace import WorkshopWorkspace
from .synthesizer.synthesizer import ObsidianSynthesizer, SynthesisReport
from .synthesizer.vault import ObsidianVaultExporter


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
    max_pages_per_source: int = 100
    max_depth: int = 2
    batch_size: int = 4
    hybrid_prose: bool = True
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
    client = http_client or HttpClientAdapter(
        cache=FetchCache(req.work_dir / "cache")
    )
    prepare_universe_sources(
        ws, uni, req.seed_urls, req.auto_discover, req.allowed_languages, client
    )
    export_dir, doc_count = run_stage1_collection(
        ws,
        uni,
        req.work_dir,
        req.allowed_languages,
        req.max_pages_per_source,
        req.max_depth,
        client,
    )
    blueprint = load_default_blueprint(req.blueprint_path)
    llm_port = llm or _build_llm(req)
    store_dir = req.work_dir / "graph_store" / uid
    graph = GraphEngine(
        blueprint, llm_port, JsonGraphStore(store_dir), batch_size=req.batch_size
    ).run(export_dir)
    synth_llm = llm_port if req.hybrid_prose else None
    report = ObsidianSynthesizer(
        blueprint, ObsidianVaultExporter(req.vault_dir), llm=synth_llm
    ).synthesize(graph)
    return UniversalPipelineResult(
        export_dir=export_dir,
        store_dir=store_dir,
        vault_dir=req.vault_dir,
        collected_documents=doc_count,
        graph=graph,
        synthesis=report,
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
