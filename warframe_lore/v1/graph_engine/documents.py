"""Read the normalized Scraper v1 export (chunks, titles, manifest).

The engine only consumes the published artifacts of a run directory; it
never imports or modifies the scraper pipeline itself.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..scraper.storage import read_json

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SourceChunk:
    """One normalized chunk with its exact provenance identifiers."""

    chunk_id: str
    document_id: str
    source_id: str
    text: str
    url: str = ""
    section: str = ""
    version: int = 1

    def content_hash(self) -> str:
        """Stable SHA-256 of the chunk text, the incrementality key."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


def _iter_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            logger.warning("Skipping malformed JSONL line in %s", path)
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def verify_manifest(export_dir: Path) -> dict[str, Any]:
    """Check the export manifest and the chunks file digest when present."""
    manifest = read_json(export_dir / "manifest.json", {})
    if not isinstance(manifest, dict):
        return {}
    chunks_entry = next(
        (f for f in manifest.get("files", []) if f.get("name") == "chunks.jsonl"),
        None,
    )
    chunks_path = export_dir / "chunks.jsonl"
    if chunks_entry and chunks_path.is_file():
        digest = hashlib.sha256(chunks_path.read_bytes()).hexdigest()
        if digest != chunks_entry.get("sha256"):
            logger.warning("chunks.jsonl digest differs from export manifest")
    return manifest


_DOC_STREAM_CANDIDATES = (
    "exports_bruts/corpus_stream_rag.jsonl",
    "corpus_stream_rag.jsonl",
    "documents.jsonl",
)


def load_document_titles(export_dir: Path) -> dict[str, str]:
    """Map document ids to titles from JSONL or JSON corpus exports."""
    from ..modalities.doc_identity import disambiguate_generic_title

    titles: dict[str, str] = {}
    stream_path = next(
        (
            export_dir / rel
            for rel in _DOC_STREAM_CANDIDATES
            if (export_dir / rel).is_file()
        ),
        None,
    )
    rows = _iter_jsonl(stream_path) if stream_path is not None else []
    if not rows:
        corpus_json = export_dir / "exports_bruts" / "corpus_brut_complet.json"
        loaded = read_json(corpus_json, []) if corpus_json.is_file() else []
        rows = loaded if isinstance(loaded, list) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_title = str(row.get("title") or row.get("page_title") or "").strip()
        doc_id = str(row.get("id") or "")
        url = str(row.get("url") or row.get("page_url") or "").strip()
        title = disambiguate_generic_title(raw_title, url) if raw_title else ""
        if url and title:
            titles[url] = title
        if doc_id and title:
            titles.setdefault(doc_id, title)
    return titles


def load_chunks(export_dir: Path) -> list[SourceChunk]:
    """Load every normalized chunk of a Scraper v1 run export."""
    chunks: list[SourceChunk] = []
    seen_ids: set[str] = set()
    for row in _iter_jsonl(export_dir / "chunks.jsonl"):
        chunk_id = str(row.get("chunk_id") or "")
        text = str(row.get("text") or "")
        if not chunk_id or not text.strip():
            continue
        url = str(row.get("url") or "")
        if chunk_id in seen_ids:
            salt = hashlib.sha1(f"{url}|{text[:80]}".encode()).hexdigest()[:6]
            base, sep, idx = chunk_id.partition("::")
            chunk_id = f"{base}-{salt}{sep}{idx}" if sep else f"{chunk_id}-{salt}"
        seen_ids.add(chunk_id)
        chunks.append(
            SourceChunk(
                chunk_id=chunk_id,
                document_id=chunk_id.split("::")[0],
                source_id=str(row.get("source_id") or ""),
                text=text,
                url=url,
                section=str(row.get("section") or ""),
                version=int(row.get("version") or 1),
            )
        )
    return chunks
