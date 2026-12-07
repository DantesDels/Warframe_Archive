"""Use case: execute collection for one universe."""

from __future__ import annotations

from typing import Any, cast

from ..observability.progress import current_reporter
from .collection.collect_sources_runner import collect_sources_sync
from .error_summary import summarize_run_errors
from .pending_children_store import (
    MAX_PENDING_CHILDREN_PER_RUN,
    offload_pending_children,
)
from .ports import UniverseRunContext
from .universe_run_helpers import (
    active_sources as _active_sources,
)
from .universe_run_helpers import (
    build_run as _build_run,
)
from .universe_run_helpers import (
    merge_caps as _merge_caps,
)
from .universe_run_helpers import (
    sync_incremental_state as _sync_incremental_state,
)


def run_universe(
    ctx: UniverseRunContext, universe: dict[str, Any],
    formats: list[str], limits: dict[str, Any],
) -> dict[str, Any]:
    uid = str(universe["id"])
    caps = cast(dict[str, Any], ctx.snapshot.capabilities_by_uid.get(uid, {}) or {})
    merged = _merge_caps(limits, caps)
    langs = cast(tuple[str, ...], merged["allowed_languages"])
    u_kw = [
        w.lower() for f in ("name", "slug", "id")
        for w in str(universe.get(f, "")).replace("-", " ").split() if len(w) >= 3
    ]
    merged["universe_keywords"] = list(
        dict.fromkeys([*u_kw, *(merged.get("topic_tags") or [])])
    )
    use_langs = langs if caps.get("allowed_languages") else None
    _sync_incremental_state(ctx, uid)
    sources = _active_sources(ctx, uid, use_langs)
    merged.setdefault("control", getattr(ctx, "control", None))
    merged.setdefault("reporter", getattr(ctx, "reporter", None))
    reporter = current_reporter(merged)
    reporter.info(f"[{universe['name']}] {len(sources)} source(s) active(s)")
    ctx.observer.event(
        "universe_started", universe_id=uid, sources=len(sources), actor="worker"
    )
    docs, errors, pending, cancelled = collect_sources_sync(ctx, sources, uid, merged)
    max_run = max(
        1, int(merged.get("max_pending_children_per_run", MAX_PENDING_CHILDREN_PER_RUN))
    )
    base = ctx.export_root.parent if getattr(ctx, "export_root", None) else None
    pending, total_p, _ = offload_pending_children(
        base, uid, pending, max_in_memory=max_run, allowed_languages=langs
    )
    run = _build_run(ctx, universe, docs, formats, errors)
    if cancelled:
        run["status"] = "cancelled"
    out_dir = ctx.export_root / uid / str(run["id"])
    if cancelled:
        reporter.info("Collecte annulée — écriture des artefacts ignorée.")
        run["manifest"] = {"document_count": len(docs), "cancelled": True}
    else:
        reporter.info("Écriture des artefacts en cours...")
        try:
            from ..UI.artifacts import emit_artifacts

            run["manifest"] = emit_artifacts(
                out_dir, universe, docs, formats,
                rag_coupling=bool(limits.get("rag_coupling")),
                graph_enabled=bool(limits.get("graph_enabled", True)),
                graph_rag_config=caps.get("graph_rag"),
                fact_check_config=caps.get("fact_check"),
                sources=sources, reporter=reporter, control=merged.get("control"),
            )
        except Exception as exc:  # noqa: BLE001
            reporter.info(f"Avertissement export artefacts : {exc}")
            run["manifest"] = {"document_count": len(docs), "error": str(exc)}
    if errors and (err_summary := summarize_run_errors(errors)):
        reporter.info(err_summary)
    if pending:
        reporter.info(
            f"{len(pending)}/{total_p} page(s) enfant(s) en attente de revue "
            f"(surplus déchargé dans pending_children/{uid}.jsonl)."
            if total_p > len(pending)
            else f"{len(pending)} page(s) enfant(s) en attente de revue."
        )
        ctx.observer.event(
            "children_pending_review", universe_id=uid,
            count=len(pending), total_discovered=total_p,
        )
    reporter.info(f"Artefacts exportés : {out_dir}")
    ctx.observer.event(
        "universe_finished", universe_id=uid, docs=len(docs),
        errors=len(errors), outcome=str(run["status"]),
    )
    return {
        "universeId": uid, "docs": docs, "run": run,
        "pending_children": pending, "cancelled": cancelled,
    }
