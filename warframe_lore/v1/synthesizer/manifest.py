"""Synthesizer manifest: content hashes and human-lock protection."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from .frontmatter import parse_frontmatter
from .ports import VaultExporterPort

MANIFEST_PATH = ".synthesizer/manifest.json"


def content_hash(payload: dict[str, Any]) -> str:
    """Stable SHA-256 of a note input payload (incrementality key)."""
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def load_manifest(exporter: VaultExporterPort) -> dict[str, str]:
    raw = exporter.read_note(MANIFEST_PATH)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(k): str(v) for k, v in parsed.items()}


def save_manifest(exporter: VaultExporterPort, manifest: dict[str, str]) -> None:
    exporter.write_note(
        MANIFEST_PATH, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )


def is_locked(note_content: str) -> bool:
    """True when the existing note frontmatter carries locked: true."""
    fields, _ = parse_frontmatter(note_content)
    return fields.get("locked") is True


def prune_stale_notes(
    exporter: VaultExporterPort,
    prev_manifest: dict[str, str],
    active_paths: set[str],
) -> list[str]:
    """Delete previously generated non-locked notes absent from ``active_paths``."""
    deleter = getattr(exporter, "delete_note", None)
    if deleter is None:
        return []
    candidates = (set(prev_manifest) | set(exporter.list_notes())) - active_paths
    removed: list[str] = []
    for rel in sorted(candidates):
        if rel.startswith("."):
            continue
        existing = exporter.read_note(rel)
        if existing is None:
            continue
        if rel.endswith(".md"):
            fields, _ = parse_frontmatter(existing)
            if fields.get("locked") is True or (
                rel not in prev_manifest and not fields.get("content_hash")
            ):
                continue
        deleter(rel)
        removed.append(rel)
    return removed
