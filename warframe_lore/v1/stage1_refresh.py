"""Incremental-state invalidation tied to declarative filter/manifest signatures.

A rerun after editing ``content_filters`` (or the manifest scope) must not silently
re-inject noise that an older cache or incremental state already accepted. The
filter signature detects such drift and forces a clean recollection; an explicit
``refresh``/``force`` flag does the same on demand.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

_SIGNATURE_KEY = "_filter_signature"
_STATE_FILES = ("incremental_state.json", "github_manifest.json", "run_checkpoint.json")


def filter_signature(blueprint: Any) -> str:
    """Stable digest of the declarative ``content_filters`` driving upstream noise."""
    filters = getattr(blueprint, "content_filters", None) or {}
    if not filters:
        return ""
    blob = json.dumps(filters, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def resolve_refresh(
    work_dir: Path, state: dict[str, Any], signature: str, *, force: bool = False
) -> bool:
    """Clear stale incremental state/caches on demand or when filters drifted."""
    previous = str(state.get(_SIGNATURE_KEY) or "")
    refresh = force or bool(signature and previous and previous != signature)
    if refresh:
        state.clear()
        _clear_caches(work_dir)
    if signature:
        state[_SIGNATURE_KEY] = signature
    return refresh


def _clear_caches(work_dir: Path) -> None:
    for name in _STATE_FILES:
        (work_dir / name).unlink(missing_ok=True)
    cache_dir = work_dir / "cache"
    if cache_dir.is_dir():
        shutil.rmtree(cache_dir, ignore_errors=True)
