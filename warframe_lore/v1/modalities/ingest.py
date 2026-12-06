"""Stage-1 artifact hook persisting uncompacted RawArchiveStore & DialogueGraphs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .archive_store import RawArchiveStore


def persist_run_modalities(
    out_dir: Path,
    docs: list[dict[str, Any]],
    sources: list[dict[str, Any]] | None = None,
    dictionaries: dict[str, dict[str, str]] | None = None,
) -> list[Path]:
    """Classify and persist intact modal archives under ``<out_dir>/modalities``."""
    src_mods: dict[str, list[str]] = {}
    for src in sources or []:
        sid = str(src.get("id") or "")
        raw_m = src.get("modalities") or (
            [src["modality"]] if src.get("modality") else []
        )
        if sid and isinstance(raw_m, list):
            src_mods[sid] = [str(m) for m in raw_m]
    store = RawArchiveStore(out_dir)
    for doc in docs:
        sid = str(doc.get("sourceId") or doc.get("source_id") or "")
        store.add_document(
            doc, source_modalities=src_mods.get(sid), dictionaries=dictionaries
        )
    store.save()
    mod_dir = out_dir / "modalities"
    return [
        p
        for p in (mod_dir / "raw_archives.jsonl", mod_dir / "dialogue_graphs.json")
        if p.is_file()
    ]
