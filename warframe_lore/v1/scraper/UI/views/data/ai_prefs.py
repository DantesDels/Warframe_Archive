"""Run queue inspection, AI synthesis preferences and summary formatting."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .....graph_engine.documents import load_chunks, load_document_titles
from .....graph_engine.extraction import group_context_batches
from .....graph_engine.json_store import JsonGraphStore
from .....graph_engine.triage import triage_and_compact_chunks


def count_run_chunks(run_dir: Path) -> int:
    """Return the number of non-empty RAG chunks in ``run_dir/chunks.jsonl``."""
    return len(load_chunks(run_dir))


def inspect_run_queue(run_dir: Path, batch_size: int) -> tuple[int, int, int]:
    """Return ``(total_digests, done_digests, remaining_batches)`` for ``run_dir``."""
    chunks = load_chunks(run_dir)
    if not chunks:
        return 0, 0, 0
    digests = triage_and_compact_chunks(chunks, load_document_titles(run_dir)).digests
    if not digests:
        return 0, 0, 0
    manifest = JsonGraphStore(run_dir / "synthese_ia" / "graph_store").load_manifest()
    pending = [d for d in digests if manifest.get(d.chunk_id) != d.content_hash()]
    est = len(group_context_batches(pending, max(1, batch_size)))
    return len(digests), len(digests) - len(pending), est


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


def load_llm_preferences(workspace: Any, universe_id: str) -> dict[str, Any]:
    """Load saved AI synthesis settings without inheriting tiny P2 budgets."""
    if not hasattr(workspace, "capabilities_for"):
        return {}
    caps = workspace.capabilities_for(universe_id) or {}
    saved = dict(caps.get("ai_synthesis") or {})
    if saved:
        return saved
    legacy = caps.get("graph_rag") or {}
    return {
        "endpoint": str(legacy.get("endpoint") or "http://127.0.0.1:8080/v1"),
        "model": str(legacy.get("model") or ""),
        "max_calls": 50,
        "max_tokens": 0,
        "batch_size": 6,
        "hybrid_prose": True,
        "depth_mode": "fast_batch",
        "narrator_persona": "",
    }


def persist_llm_preferences(workspace: Any, universe_id: str, config: Any) -> None:
    """Save non-secret AI synthesis settings onto universe capabilities."""
    if not hasattr(workspace, "capabilities_for"):
        return
    caps = dict(workspace.capabilities_for(universe_id))
    caps["ai_synthesis"] = {
        "endpoint": config.endpoint,
        "model": config.model,
        "max_calls": config.max_calls,
        "max_tokens": config.max_tokens,
        "batch_size": config.batch_size,
        "hybrid_prose": config.hybrid_prose,
        "depth_mode": getattr(config, "depth_mode", "fast_batch"),
        "narrator_persona": getattr(config, "narrator_persona", ""),
    }
    if hasattr(workspace, "set_capabilities"):
        workspace.set_capabilities(universe_id, caps)


def format_synthesis_summary(outcome: Any) -> str:
    """Build a concise French summary message for a completed AI synthesis run."""
    grim = getattr(outcome, "grimoire_path", None)
    grim_line = f"\n• Grimoire : {grim}" if grim is not None else ""
    return (
        f"Synthèse IA terminée dans :\n{outcome.vault_dir}\n\n"
        f"• Entités : {outcome.entities}  |  Relations : {outcome.relations}\n"
        f"• Notes écrites : {outcome.written}  |  À jour : {outcome.up_to_date}"
        f"  |  Verrouillées : {outcome.locked}\n"
        f"• Appels LLM : {outcome.llm_calls}  |  Tokens : {outcome.tokens_used}"
        f"{grim_line}"
    )
