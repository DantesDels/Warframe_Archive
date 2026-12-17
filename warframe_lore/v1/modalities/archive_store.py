"""RawArchiveStore: intact primary archives & dialogue graphs (never compacted)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..graph_engine.triage.filters import (
    NoisePolicy,
    is_noise_document,
    noise_policy_from_blueprint,
)
from ..scraper.collect.wikitext.sanitize import sanitize_wikitext
from ..scraper.storage import read_json, write_json
from .archive_helpers import (
    extract_subject_keys,
    iter_raw_export_docs,
    parse_dialogue_doc,
)
from .classifier import DocumentModality, classify_document_modality
from .dialogue_models import DialogueGraph
from .doc_identity import disambiguate_generic_title, unique_document_id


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
        eid = str(raw.get("entry_id") or raw.get("id") or "")
        skeys = [str(k) for k in (raw.get("subject_keys") or [])]
        return cls(
            eid, str(raw.get("title") or ""), classify_document_modality(raw),
            str(raw.get("text") or ""), str(raw.get("url") or ""),
            str(raw.get("source_id") or ""), str(raw.get("category") or ""), skeys,
        )

class RawArchiveStore:
    """Persistent store of intact primary archives and normalized dialogue graphs."""

    def __init__(self, root_dir: Path | str) -> None:
        self.root = Path(root_dir)
        self.entries: list[RawArchiveEntry] = []
        self.dialogue_graphs: list[DialogueGraph] = []
        self._seen_ids: set[str] = set()

    def add_document(
        self, doc: dict[str, Any], *, source_modalities: list[str] | None = None,
        dictionaries: dict[str, dict[str, str]] | None = None,
        policy: NoisePolicy | None = None,
    ) -> None:
        """Classify and store a document intact (or normalize if dialogue_graph)."""
        mod = classify_document_modality(doc, source_modalities=source_modalities)
        raw_id = str(doc.get("id") or doc.get("name") or "")
        url = str(doc.get("url") or doc.get("page_url") or doc.get("source_url") or "")
        raw_t = doc.get("title") or doc.get("page_title") or doc.get("name") or raw_id
        title = disambiguate_generic_title(str(raw_t), url)
        src_id = str(doc.get("sourceId") or doc.get("source_id") or raw_id)
        doc_id = unique_document_id(self._seen_ids, raw_id, src_id, url, title)
        if mod == "dialogue_graph":
            dg = parse_dialogue_doc(doc, title=title, source_id=src_id,
                                    source_url=url, dictionaries=dictionaries)
            if dg is not None:
                return self.dialogue_graphs.append(dg)
        raw_txt = str(doc.get("content_markdown") or doc.get("content") or "").strip()
        text, cat = sanitize_wikitext(raw_txt), str(doc.get("category") or "")
        if text and not is_noise_document(title, url, text, cat, policy=policy):
            keys = extract_subject_keys(title, cat)
            entry = RawArchiveEntry(doc_id, title, mod, text, url, src_id, cat, keys)
            self.entries.append(entry)

    def save(self) -> None:
        """Persist intact entries and dialogue graphs under ``<root>/modalities``."""
        mod_dir = self.root / "modalities"
        mod_dir.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(e.to_dict(), ensure_ascii=False) for e in self.entries]
        (mod_dir / "raw_archives.jsonl").write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
        )
        graphs = [g.to_dict() for g in self.dialogue_graphs]
        write_json(mod_dir / "dialogue_graphs.json", graphs)

    @classmethod
    def load_or_build(
        cls, export_dir: Path | str, *, blueprint: Any = None
    ) -> RawArchiveStore:
        """Load persisted modalities or hydrate intact docs from ``export_dir``."""
        root, store = Path(export_dir), cls(export_dir)
        policy = noise_policy_from_blueprint(blueprint)
        arch_p = root / "modalities" / "raw_archives.jsonl"
        diag_p = root / "modalities" / "dialogue_graphs.json"
        if arch_p.is_file() or diag_p.is_file():
            raw_a = arch_p.read_text(encoding="utf-8") if arch_p.is_file() else ""
            for line in raw_a.splitlines():
                if line.strip():
                    store._ingest_persisted_row(json.loads(line), policy)
            for raw_g in read_json(diag_p, []) or []:
                if isinstance(raw_g, dict):
                    store.dialogue_graphs.append(DialogueGraph.from_dict(raw_g))
            return store
        for doc in iter_raw_export_docs(root):
            store.add_document(doc, policy=policy)
        return store

    def _ingest_persisted_row(
        self, raw_row: dict[str, Any], policy: NoisePolicy | None = None
    ) -> None:
        e = RawArchiveEntry.from_dict(raw_row)
        if e.modality == "dialogue_graph":
            dg = parse_dialogue_doc(
                {"content": e.text}, title=e.title or e.entry_id,
                source_id=e.source_id, source_url=e.url,
            )
            if dg is not None:
                return self.dialogue_graphs.append(dg)
        e.text = sanitize_wikitext(e.text)
        e.title = disambiguate_generic_title(e.title, e.url)
        e.entry_id = unique_document_id(
            self._seen_ids, e.entry_id, e.source_id, e.url, e.title
        )
        if e.text and not is_noise_document(
            e.title, e.url, e.text, e.category, policy=policy
        ):
            self.entries.append(e)
