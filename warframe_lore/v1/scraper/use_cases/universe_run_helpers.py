"""Pure helpers supporting the one-universe collection use case."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from ..collect.language import (
    canonical_locale_url_key,
    is_url_language_allowed,
    normalize_allowed_languages,
)
from .collection.scheduler_helpers import sync_incremental_state
from .ports import UniverseRunContext

__all__ = [
    "active_sources",
    "build_run",
    "merge_caps",
    "resume_completed",
    "save_checkpoint",
    "sync_incremental_state",
]


def active_sources(
    ctx: UniverseRunContext, uid: str, langs: tuple[str, ...] | None = None
) -> list[dict[str, Any]]:
    allowed = {"approved", "active"}
    sources = cast(list[dict[str, Any]], ctx.snapshot.sources_by_uid.get(uid, []))
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for src in sources:
        if str(src.get("status")) not in allowed and not bool(src.get("selected")):
            continue
        loc = str(src.get("location", "")).strip()
        if langs and not is_url_language_allowed(loc, langs):
            continue
        key = canonical_locale_url_key(loc) if langs else loc.rstrip("/").casefold()
        if key and key not in seen:
            seen.add(key)
            out.append(src)
    return out


def build_run(
    ctx: UniverseRunContext, universe: dict[str, Any],
    docs: list[dict[str, Any]], formats: list[str], errors: list[str],
) -> dict[str, Any]:
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    uid = str(universe["id"])
    snap = ctx.snapshot
    counts = {
        "discovered": len(cast(list[Any], snap.candidates_by_uid.get(uid, []))),
        "approved": len(cast(list[Any], snap.sources_by_uid.get(uid, []))),
        "fetched": len(docs), "sorted": len(docs), "emitted": len(docs),
    }
    sinks = [
        {"name": f.upper(), "count": len(docs), "status": "done"} for f in formats
    ]
    return {
        "id": f"run-{uid}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}",
        "universeIds": [uid], "startedAt": now,
        "status": "done" if docs or not errors else "failed",
        "counts": counts, "formats": formats, "errors": errors, "sinks": sinks,
    }


def merge_caps(limits: dict[str, Any], caps: dict[str, Any]) -> dict[str, Any]:
    raw_c = cast(dict[str, Any], (caps or {}).get("crawl", {}) or {})
    merged: dict[str, Any] = {**limits, "capabilities": caps}
    for key in (
        "max_pages", "max_depth", "same_host_only", "max_manifest_urls",
        "per_host_concurrency", "max_concurrency", "per_host_delay",
        "max_retries", "source_timeout_seconds", "topic_tags", "mode",
    ):
        if key in raw_c:
            k_map = {"max_pages": "max_pages_per_source", "mode": "crawl_mode"}
            merged[k_map.get(key, key)] = raw_c[key]
    for opt_key in ("multimodal", "self_heal"):
        if opt_key in (caps or {}) and opt_key not in merged:
            merged[opt_key] = caps[opt_key]
    merged["allowed_languages"] = normalize_allowed_languages(
        (caps or {}).get("allowed_languages") or merged.get("allowed_languages")
    )
    pages = int(merged.get("max_pages_per_source", 25) or 25)
    if float(merged.get("source_timeout_seconds", 0) or 0) <= 0:
        merged["source_timeout_seconds"] = min(600, max(120, int(pages * 0.5)))
    return merged


def resume_completed(
    checkpoint: Any, uid: str, sources: list[dict[str, Any]]
) -> set[str]:
    if checkpoint is None:
        return set()
    try:
        from ..storage import read_json

        p = cast(dict[str, Any], read_json(checkpoint, {}))
    except Exception:
        return set()
    if str(p.get("universe_id")) != uid or str(p.get("status", "")) == "done":
        return set()
    if isinstance(done := p.get("completed_source_ids"), list):
        return {str(item) for item in done}
    idx = int(p.get("last_source_index", 0) or 0)
    return {
        str(s.get("id") or s.get("location") or i)
        for i, s in enumerate(sources, start=1) if i <= idx
    }


def save_checkpoint(
    control: Any, checkpoint: Any, uid: str, done_ids: set[str],
    docs: list[dict[str, Any]], errors: list[str],
    pending: list[dict[str, str]], status: str,
) -> None:
    if checkpoint and control:
        control.checkpoint(
            checkpoint,
            {
                "universe_id": uid, "completed_source_ids": sorted(done_ids),
                "docs": len(docs), "errors": len(errors),
                "pending_children": len(pending), "status": status,
            },
        )
