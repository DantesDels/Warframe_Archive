"""Bridge connecting raw scraped runs to GraphEngine and ObsidianSynthesizer."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any

from .....blueprint import load_default_blueprint
from .....synthesis_runner import run_synthesis
from ....adapters.outbound.llm.endpoint_probe import (
    LOCAL_LLM_PRESETS,
    detect_parallel_slots,
    discover_reachable_endpoint,
    normalize_openai_endpoint,
    probe_openai_models,
)
from ....adapters.outbound.llm.openai_compat import LlmBudget, OpenAiCompatLlmAdapter
from .ai_prefs import count_run_chunks, find_latest_run, inspect_run_queue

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

resolve_blueprint = load_default_blueprint
probe_llm_models = probe_openai_models


@dataclass(frozen=True, slots=True)
class AiSynthesisConfig:
    """User-configured LLM and blueprint parameters for downstream synthesis."""

    endpoint: str
    model: str
    api_key: str = ""
    max_calls: int = 50
    max_tokens: int = 0
    batch_size: int = 12
    hybrid_prose: bool = True
    depth_mode: str = "fast_batch"
    narrator_persona: str = ""
    compile_grimoire: bool = True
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
    grimoire_path: Path | None = None


def run_ai_synthesis(
    run_dir: Path,
    config: AiSynthesisConfig,
    *,
    llm_adapter: Any | None = None,
    workspace: Any | None = None,
    universe_id: str = "",
    on_progress: Callable[[int, int, int], None] | None = None,
    on_stage_status: Callable[[str], None] | None = None,
    stop_event: Event | None = None,
) -> AiSynthesisOutcome:
    """Run GraphEngine, ObsidianSynthesizer and AI truth arbitration on ``run_dir``."""
    if not (run_dir / "chunks.jsonl").is_file():
        raise FileNotFoundError("Aucun fichier chunks.jsonl trouvé dans ce run.")
    if llm_adapter is None and not config.model.strip():
        raise ValueError("Un nom de modèle IA est requis avant la rédaction.")
    blueprint = resolve_blueprint(config.blueprint_path)
    key = (
        config.api_key.strip()
        or os.environ.get("WF_LLM_API_KEY", "")
        or os.environ.get("OPENAI_API_KEY", "")
    )
    budget = LlmBudget(
        enabled=True, endpoint=normalize_openai_endpoint(config.endpoint),
        model=config.model.strip(), max_tokens=max(0, int(config.max_tokens)),
        max_calls=max(0, int(config.max_calls)), api_key=key,
    )
    llm = llm_adapter if llm_adapter is not None else OpenAiCompatLlmAdapter(budget)
    workers = 1 if llm_adapter is not None else detect_parallel_slots(config.endpoint)
    run = run_synthesis(
        run_dir, blueprint, llm,
        universe_name=universe_id or run_dir.parent.name,
        batch_size=config.batch_size, max_workers=workers,
        hybrid_prose=config.hybrid_prose, depth_mode=config.depth_mode,
        narrator_persona=config.narrator_persona,
        grimoire_path=(
            run_dir / "synthese_ia" / "Grimoire_Complet.md"
            if config.compile_grimoire else None
        ),
        workspace=workspace, universe_id=universe_id,
        on_progress=on_progress, on_stage_status=on_stage_status,
        stop_event=stop_event,
    )
    calls, toks = int(getattr(llm, "calls", 0)), int(getattr(llm, "tokens_used", 0))
    return AiSynthesisOutcome(
        run.export_dir, run.store_dir, run.vault_dir,
        len(run.graph.entities), len(run.graph.relations),
        len(run.synthesis.written), len(run.synthesis.up_to_date),
        len(run.synthesis.locked), calls, toks, run.grimoire_path,
    )
