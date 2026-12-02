"""Bridge connecting raw scraped runs to GraphEngine and ObsidianSynthesizer."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any

from .....blueprint import Blueprint, load_default_blueprint
from .....graph_engine.documents import load_chunks
from .....graph_engine.engine import GraphEngine
from .....graph_engine.extraction import group_context_batches
from .....graph_engine.json_store import JsonGraphStore
from .....synthesizer.synthesizer import ObsidianSynthesizer
from .....synthesizer.vault import ObsidianVaultExporter
from ....adapters.outbound.llm.endpoint_probe import (
    LOCAL_LLM_PRESETS,
    discover_reachable_endpoint,
    normalize_openai_endpoint,
    probe_openai_models,
)
from ....adapters.outbound.llm.openai_compat import LlmBudget, OpenAiCompatLlmAdapter

__all__ = [
    "LOCAL_LLM_PRESETS",
    "AiSynthesisConfig",
    "AiSynthesisOutcome",
    "count_run_chunks",
    "discover_reachable_endpoint",
    "find_latest_run",
    "inspect_run_queue",
    "normalize_openai_endpoint",
    "probe_llm_models",
    "resolve_blueprint",
    "run_ai_synthesis",
]


@dataclass(frozen=True, slots=True)
class AiSynthesisConfig:
    """User-configured LLM and blueprint parameters for downstream synthesis."""

    endpoint: str
    model: str
    api_key: str = ""
    max_calls: int = 50
    max_tokens: int = 0
    batch_size: int = 6
    hybrid_prose: bool = False
    blueprint_path: Path | None = None


@dataclass(frozen=True, slots=True)
class AiSynthesisOutcome:
    """Summary returned after GraphEngine + ObsidianSynthesizer finish."""

    run_dir: Path
    store_dir: Path
    vault_dir: Path
    entities: int
    relations: int
    written: int
    up_to_date: int
    locked: int
    llm_calls: int
    tokens_used: int


def count_run_chunks(run_dir: Path) -> int:
    """Return the number of non-empty RAG chunks in ``run_dir/chunks.jsonl``."""
    return len(load_chunks(run_dir))


def inspect_run_queue(run_dir: Path, batch_size: int) -> tuple[int, int, int]:
    """Return ``(total_chunks, done_chunks, remaining_batches)`` for ``run_dir``."""
    chunks = load_chunks(run_dir)
    if not chunks:
        return 0, 0, 0
    store = JsonGraphStore(run_dir / "synthese_ia" / "graph_store")
    manifest = store.load_manifest()
    pending = [c for c in chunks if manifest.get(c.chunk_id) != c.content_hash()]
    done = len(chunks) - len(pending)
    est_batches = len(group_context_batches(pending, max(1, batch_size)))
    return len(chunks), done, est_batches


def find_latest_run(
    export_root: Path, selected_file: Path | None = None
) -> Path | None:
    """Resolve the target run directory from the selection or latest ``run-*``."""
    if selected_file is not None:
        for parent in (selected_file, *selected_file.parents):
            if parent.is_dir() and parent.name.startswith("run-"):
                return parent
    if not export_root.is_dir():
        return None
    runs = sorted(
        (d for d in export_root.iterdir() if d.is_dir() and d.name.startswith("run-")),
        key=lambda p: p.name,
        reverse=True,
    )
    return runs[0] if runs else None


def resolve_blueprint(custom_path: Path | None = None) -> Blueprint:
    """Load a custom YAML/JSON blueprint or ``configs/blueprint.default.yaml``."""
    return load_default_blueprint(custom_path)


def probe_llm_models(endpoint: str, api_key: str = "") -> list[str]:
    """Query ``GET <endpoint>/models`` on an OpenAI-compatible server."""
    return probe_openai_models(endpoint, api_key)


def run_ai_synthesis(
    run_dir: Path,
    config: AiSynthesisConfig,
    *,
    llm_adapter: Any | None = None,
    on_progress: Callable[[int, int, int], None] | None = None,
    on_stage_status: Callable[[str], None] | None = None,
    stop_event: Event | None = None,
) -> AiSynthesisOutcome:
    """Run GraphEngine then ObsidianSynthesizer on one raw run directory."""
    if not (run_dir / "chunks.jsonl").is_file():
        raise FileNotFoundError(
            "Aucun fichier chunks.jsonl trouvé dans ce run. "
            "Relancez une collecte avec le couplage RAG activé."
        )
    if llm_adapter is None and not config.model.strip():
        raise ValueError("Un nom de modèle IA est requis avant la rédaction.")
    blueprint = resolve_blueprint(config.blueprint_path)
    key = (
        config.api_key.strip()
        or os.environ.get("WF_LLM_API_KEY", "")
        or os.environ.get("OPENAI_API_KEY", "")
    )
    budget = LlmBudget(
        enabled=True,
        endpoint=normalize_openai_endpoint(config.endpoint),
        model=config.model.strip(),
        max_tokens=max(0, int(config.max_tokens)),
        max_calls=max(0, int(config.max_calls)),
        api_key=key,
    )
    llm = llm_adapter if llm_adapter is not None else OpenAiCompatLlmAdapter(budget)
    synth_root = run_dir / "synthese_ia"
    store_dir, vault_dir = synth_root / "graph_store", synth_root / "vault"
    graph = GraphEngine(
        blueprint, llm, JsonGraphStore(store_dir), batch_size=config.batch_size
    ).run(run_dir, on_progress=on_progress, stop_event=stop_event)
    synth_llm = llm if config.hybrid_prose else None
    synth_cb = (
        (lambda d, t: on_stage_status(f"Vault : {d}/{t} fiches…"))
        if on_stage_status is not None
        else None
    )
    report = ObsidianSynthesizer(
        blueprint, ObsidianVaultExporter(vault_dir), llm=synth_llm
    ).synthesize(graph, on_progress=synth_cb, stop_event=stop_event)
    return AiSynthesisOutcome(
        run_dir=run_dir,
        store_dir=store_dir,
        vault_dir=vault_dir,
        entities=len(graph.entities),
        relations=len(graph.relations),
        written=len(report.written),
        up_to_date=len(report.up_to_date),
        locked=len(report.locked),
        llm_calls=int(getattr(llm, "calls", 0)),
        tokens_used=int(getattr(llm, "tokens_used", 0)),
    )
