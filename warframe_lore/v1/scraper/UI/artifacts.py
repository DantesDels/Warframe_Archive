"""Artifact export orchestration for the execution worker."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

from ...modalities.ingest import persist_run_modalities
from ..graph.run_graph import write_run_graph
from ..observability.progress import stop_requested
from .exports.buckets import write_buckets
from .exports.markdown import write_corpora
from .runtime.artifact_ai import run_ai_artifact_passes
from .runtime.artifact_formats import (
    raw_export_path as _raw_export_path,
)
from .runtime.artifact_formats import (
    write_csv as _write_csv,
)
from .runtime.artifact_formats import (
    write_json as _write_json,
)
from .runtime.artifact_formats import (
    write_jsonl as _write_jsonl,
)
from .runtime.artifact_formats import (
    write_md as _write_md,
)
from .runtime.artifact_formats import (
    write_sql as _write_sql,
)
from .runtime.artifact_rag import (
    chunk_text,
)
from .runtime.artifact_rag import (
    write_chunks as _write_chunks,
)
from .runtime.artifact_rag import (
    write_parquet as _write_parquet,
)
from .runtime.artifact_rag import (
    write_vector_adapter as _write_vector_adapter,
)

__all__ = ["chunk_text", "emit_artifacts"]


def emit_artifacts(
    out_dir: Path,
    universe: dict[str, Any],
    docs: list[dict[str, Any]],
    formats: list[str],
    *,
    rag_coupling: bool = False,
    **kwargs: Any,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    reporter = kwargs.get("reporter")
    generated_at = datetime.now(UTC).isoformat()
    skipped = {"content", "content_markdown", "sections"}
    rows = [
        {key: value for key, value in doc.items() if key not in skipped}
        for doc in docs
    ]
    files: list[Path] = []
    writers = {
        "json": lambda: _write_json(_raw_export_path(out_dir, "json"), docs),
        "jsonl": lambda: _write_jsonl(_raw_export_path(out_dir, "jsonl"), docs),
        "csv": lambda: _write_csv(_raw_export_path(out_dir, "csv"), rows),
        "markdown": lambda: _write_md(
            _raw_export_path(out_dir, "markdown"), universe, docs
        ),
        "sql": lambda: _write_sql(_raw_export_path(out_dir, "sql"), docs),
        "nosql": lambda: _write_json(
            _raw_export_path(out_dir, "nosql"),
            {"collection": "documents", "items": docs},
        ),
    }
    for fmt in formats:
        writer = writers.get(fmt)
        if writer is None:
            continue
        path = writer()
        if path:
            files.append(path)
        if reporter is not None:
            reporter.export(fmt.upper())
    control = kwargs.get("control")
    should_stop = kwargs.get("should_stop")
    if should_stop is None and control is not None:
        should_stop = partial(stop_requested, {}, control)
    cancelled = bool(should_stop and should_stop())
    if bool(kwargs.get("write_heuristic_exports", False)) and not cancelled:
        files.extend(write_buckets(out_dir, docs, generated_at))
        files.extend(write_corpora(out_dir, universe, docs, generated_at))
    if rag_coupling and not cancelled:
        if reporter is not None:
            reporter.emit("export", "Indexation des chunks RAG...", percent=95)
        files.append(_write_chunks(out_dir / "chunks.jsonl", universe, docs))
        files.extend(
            persist_run_modalities(out_dir, docs, kwargs.get("sources"))
        )
        files.append(
            _write_vector_adapter(out_dir / "vectors.sqlite.json", universe, docs)
        )
        parquet = _write_parquet(out_dir / "chunks.parquet", universe, docs)
        if parquet:
            files.append(parquet)
    if bool(kwargs.get("graph_enabled", True)) and not (should_stop and should_stop()):
        files.extend(write_run_graph(out_dir, universe, docs))
    graph_rag_cfg = kwargs.get("graph_rag_config")
    fc_cfg = kwargs.get("fact_check_config")
    files.extend(
        run_ai_artifact_passes(
            out_dir, universe, docs,
            sources=kwargs.get("sources"),
            reporter=reporter,
            should_stop=should_stop, control=control,
            graph_rag_config=graph_rag_cfg,
            graph_rag_enabled=bool(kwargs.get("graph_rag_enabled")),
            fact_check_config=fc_cfg,
            fact_check_enabled=bool(kwargs.get("fact_check_enabled")),
        )
    )
    manifest = _manifest(out_dir, universe, docs, files)
    _write_json(out_dir / "manifest.json", manifest)
    return manifest


def _manifest(
    out_dir: Path,
    universe: dict[str, Any],
    docs: list[dict[str, Any]],
    files: list[Path],
) -> dict[str, Any]:
    return {
        "schema_version": "1.1",
        "universe": {"id": universe.get("id"), "name": universe.get("name")},
        "document_count": len(docs),
        "files": [
            {
                "name": path.name,
                "relative_path": path.relative_to(out_dir).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "bytes": path.stat().st_size,
            }
            for path in files
        ],
    }
