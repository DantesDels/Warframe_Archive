"""RawArchiveStore: intact primary archives & dialogue graphs (never compacted)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..scraper.storage import read_json, write_json
from .archive_helpers import (
    extract_subject_keys,
    iter_raw_export_docs,
    try_parse_inline_json,
)
from .classifier import DocumentModality, classify_document_modality
from .dialogue_models import DialogueGraph
from .dialogue_normalizer import normalize_dialogue_payload


@dataclass(slots=True)
class RawArchiveEntry:
    """One uncompacted primary archive, media feed or narrative source document."""

    entry_id: str
    title: str
    modality: DocumentModality
    text: str
    url: str = ""
    source_id: str = ""
    category: str = ""
    subject_keys: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> RawArchiveEntry:
        return cls(
            entry_id=str(raw.get("entry_id") or raw.get("id") or ""),
            title=str(raw.get("title") or ""),
            modality=classify_document_modality(raw),
            text=str(raw.get("text") or ""),
            url=str(raw.get("url") or ""),
            source_id=str(raw.get("source_id") or ""),
            category=str(raw.get("category") or ""),
            subject_keys=[str(k) for k in (raw.get("subject_keys") or [])],
        )


class RawArchiveStore:
    """Persistent store of intact primary archives and normalized dialogue graphs."""

    def __init__(self, root_dir: Path | str) -> None:
        self.root = Path(root_dir)
        self.entries: list[RawArchiveEntry] = []
        self.dialogue_graphs: list[DialogueGraph] = []

    def add_document(
        self,
        doc: dict[str, Any],
        *,
        source_modalities: list[str] | None = None,
        dictionaries: dict[str, dict[str, str]] | None = None,
    ) -> None:
        """Classify and store a document intact (or normalize if dialogue_graph)."""
        mod = classify_document_modality(doc, source_modalities=source_modalities)
        doc_id = str(doc.get("id") or doc.get("name") or f"raw-{len(self.entries)}")
        title = str(
            doc.get("title") or doc.get("page_title") or doc.get("name") or doc_id
        )
        url = str(doc.get("url") or doc.get("page_url") or doc.get("source_url") or "")
        src_id = str(doc.get("sourceId") or doc.get("source_id") or doc_id)
        if mod == "dialogue_graph":
            payload = (
                doc.get("dialogue_graph")
                or doc.get("data")
                or try_parse_inline_json(doc)
            )
            graph = normalize_dialogue_payload(
                payload, name=title, source_id=src_id,
                source_url=url, dictionaries=dictionaries,
            )
            if graph is not None:
                self.dialogue_graphs.append(graph)
                return
        text = str(doc.get("content_markdown") or doc.get("content") or "").strip()
        if not text:
            return
        cat = str(doc.get("category") or "")
        entry = RawArchiveEntry(
            doc_id, title, mod, text, url, src_id, cat, extract_subject_keys(title, cat)
        )
        self.entries.append(entry)

    def save(self) -> None:
        """Persist intact entries and dialogue graphs under ``<root>/modalities``."""
        mod_dir = self.root / "modalities"
        mod_dir.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(e.to_dict(), ensure_ascii=False) for e in self.entries]
        (mod_dir / "raw_archives.jsonl").write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
        )
        write_json(
            mod_dir / "dialogue_graphs.json",
            [g.to_dict() for g in self.dialogue_graphs],
        )

    @classmethod
    def load_or_build(cls, export_dir: Path | str) -> RawArchiveStore:
        """Load persisted modalities or hydrate intact docs from ``export_dir``."""
        root = Path(export_dir)
        store = cls(root)
        arch_path = root / "modalities" / "raw_archives.jsonl"
        diag_path = root / "modalities" / "dialogue_graphs.json"
        if arch_path.is_file() or diag_path.is_file():
            if arch_path.is_file():
                for ln in arch_path.read_text(encoding="utf-8").splitlines():
                    if ln.strip():
                        store.entries.append(RawArchiveEntry.from_dict(json.loads(ln)))
            for raw_g in read_json(diag_path, []) or []:
                if isinstance(raw_g, dict):
                    store.dialogue_graphs.append(DialogueGraph.from_dict(raw_g))
            return store
        for doc in iter_raw_export_docs(root):
            store.add_document(doc)
        return store
