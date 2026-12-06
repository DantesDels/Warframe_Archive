"""I/O and subject-key helpers for RawArchiveStore."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..scraper.semantic.models import canonical_key
from ..scraper.storage import read_json


def try_parse_inline_json(doc: dict[str, Any]) -> Any:
    """Attempt to decode JSON dialogue payloads stored inside text fields."""
    raw = str(doc.get("content") or doc.get("content_markdown") or "").strip()
    if raw.startswith(("[", "{")):
        try:
            return json.loads(raw)
        except ValueError:
            return None
    return None


def extract_subject_keys(title: str, category: str) -> list[str]:
    """Build normalized lookup keys linking an archive entry to entities."""
    base = title.split("/", 1)[0].split(":", 1)[-1].strip()
    keys = {canonical_key(title), canonical_key(base)}
    for cat in category.split(","):
        if ck := canonical_key(cat.strip()):
            keys.add(ck)
    return sorted(k for k in keys if k)


def iter_raw_export_docs(export_dir: Path) -> list[dict[str, Any]]:
    """Read intact raw documents from a Scraper v1 export directory."""
    for rel in (
        "exports_bruts/corpus_stream_rag.jsonl",
        "corpus_stream_rag.jsonl",
        "documents.jsonl",
    ):
        p = export_dir / rel
        if p.is_file():
            return [
                json.loads(ln)
                for ln in p.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
    json_p = export_dir / "exports_bruts" / "corpus_brut_complet.json"
    if json_p.is_file():
        loaded = read_json(json_p, [])
        if isinstance(loaded, list):
            return [d for d in loaded if isinstance(d, dict)]
    return []


def expand_local_file_docs(
    fp: Path, raw_txt: str, is_dialogue: bool
) -> list[dict[str, Any]]:
    """Unpack JSON page buckets into individual docs or wrap single files intact."""
    if (
        fp.suffix.lower() == ".json"
        and not is_dialogue
        and raw_txt.lstrip().startswith("{")
    ):
        try:
            parsed = json.loads(raw_txt)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            for key in ("pages", "documents", "items", "entries"):
                items = parsed.get(key)
                if isinstance(items, list) and items and isinstance(items[0], dict):
                    return [
                        {
                            "id": f"{fp.stem}-{idx}",
                            "title": str(
                                it.get("title")
                                or it.get("page_title")
                                or f"{fp.stem}-{idx}"
                            ),
                            "url": str(
                                it.get("url") or it.get("_source") or fp.as_posix()
                            ),
                            "category": str(it.get("category") or ""),
                            "content": str(
                                it.get("content_markdown")
                                or it.get("content")
                                or it.get("text")
                                or ""
                            ),
                        }
                        for idx, it in enumerate(items)
                        if isinstance(it, dict)
                    ]
    return [
        {
            "id": f"local-{fp.stem.lower()}",
            "title": fp.name,
            "url": fp.as_posix(),
            "content": raw_txt,
        }
    ]
