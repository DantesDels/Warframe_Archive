"""Synchronous collection entry point with checkpointing for one universe run."""

from __future__ import annotations

import asyncio
from typing import Any, cast

from ...collect.crawl_filter import crawl_url_priority
from ...observability.progress import current_reporter, stop_requested
from ..ports import UniverseRunContext
from ..universe_run_helpers import resume_completed as _resume_completed
from ..universe_run_helpers import save_checkpoint as _save_checkpoint_v2
from .async_collect import collect_sources_async


def _source_priority_key(src: dict[str, Any]) -> int:
    kind = str(src.get("kind") or "").lower()
    loc = str(src.get("location") or "").lower()
    disc = str(src.get("discoveredBy") or "").lower()
    score = crawl_url_priority(loc)
    if kind in {"github_directory", "json_preset", "local_directory"}:
        score += 8
    elif kind == "wiki" or "category:" in loc or "wikipedia.org" in loc:
        score += 5
    if disc in {"manifest_review", "child"}:
        score -= 4
    return -score


def collect_sources_sync(
    ctx: UniverseRunContext,
    sources: list[dict[str, Any]],
    uid: str,
    limits: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, str]], bool]:
    """Drive the bounded async scheduler and persist resume checkpoints."""
    sources = sorted(sources, key=_source_priority_key)
    state_map: dict[str, Any] = cast(dict[str, Any], ctx.state)
    state_map.setdefault(uid, {}).setdefault("_connector_state", {})
    control = getattr(ctx, "control", None)
    checkpoint = getattr(ctx, "checkpoint_path", None)
    resume_ids = _resume_completed(checkpoint, uid, sources)
    reporter = current_reporter(limits)

    def progress_cb(done_count: int, source: dict[str, Any]) -> None:
        percent = min(90, 5 + int(done_count / max(len(sources), 1) * 85))
        loc = str(source.get("location", ""))[:48]
        ctx.observer.progress(percent, f"{done_count}/{len(sources)} — {loc}")

    def on_source_done(_src: Any, s_docs: list[Any], s_errs: list[str]) -> None:
        for doc in s_docs:
            tag = " (cache)" if doc.get("fromCache") else ""
            reporter.info(f"Collecté{tag} : {doc.get('title', '')}")
        for error in s_errs:
            ctx.observer.event(
                "source_warning", universe_id=uid, message=error, outcome="warning"
            )

    def checkpoint_cb(
        done_ids: set[str],
        d: list[dict[str, Any]],
        e: list[str],
        p: list[dict[str, str]],
        status: str,
    ) -> None:
        _save_checkpoint_v2(control, checkpoint, uid, done_ids, d, e, p, status)

    docs, errors, pending, cancelled = asyncio.run(
        collect_sources_async(
            ctx,
            sources,
            uid,
            limits,
            resume_completed=resume_ids,
            checkpoint_cb=checkpoint_cb,
            progress_cb=progress_cb,
            on_source_done=on_source_done,
        )
    )
    if stop_requested(limits, control) and not cancelled:
        cancelled = True
    return docs, errors, pending, cancelled
