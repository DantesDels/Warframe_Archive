"""Stage 1 collection runner helper for the universal 4-stage pipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from .scraper.discovery.service import discover
from .scraper.storage import read_json, write_json
from .scraper.UI.manual_import import infer_source_kind, normalize_location
from .scraper.UI.workspace import WorkshopWorkspace
from .scraper.use_cases.apply_result import apply_result
from .scraper.use_cases.ports import ExecutionObserver
from .scraper.use_cases.run_universe import run_universe
from .stage1_refresh import resolve_refresh

logger = logging.getLogger(__name__)


class _NullObserver:
    def progress(self, percent: int, step: str) -> None:
        return None

    def log(self, message: str) -> None:
        return None

    def event(self, event_type: str, **payload: Any) -> None:
        return None


@dataclass
class _Stage1Context:
    client: Any
    http_client: Any
    export_root: Path
    snapshot: Any
    state: dict[str, Any]
    observer: ExecutionObserver
    checkpoint_path: Path


def prepare_universe_sources(
    ws: WorkshopWorkspace,
    uni: dict[str, Any],
    seed_urls: list[str],
    auto_discover: bool,
    allowed_languages: tuple[str, ...],
    client: Any,
) -> None:
    """Register seed URLs and optional discovered sources on the target universe."""
    uid = str(uni["id"])
    existing = {
        str(s.get("location", "")).rstrip("/").casefold()
        for s in ws.sources_for(uid)
    }
    for raw in seed_urls:
        loc = normalize_location(raw)
        if loc and loc.rstrip("/").casefold() not in existing:
            ws.add_manual_source(uid, loc, kind=infer_source_kind(loc))
            existing.add(loc.rstrip("/").casefold())
    if not auto_discover:
        return
    cands = discover(
        uni,
        55,
        settings={
            "allowed_languages": allowed_languages,
            "discovery_git": True,
            "http_client": client,
        },
    )
    for cand in cands:
        key = cand.location.rstrip("/").casefold()
        if key not in existing:
            ws.add_manual_source(uid, cand.location, kind=cand.kind)
            existing.add(key)


def run_stage1_collection(
    ws: WorkshopWorkspace, uni: dict[str, Any], work_dir: Path,
    allowed_languages: tuple[str, ...], max_pages_per_source: int,
    max_depth: int, client: Any, *, refresh: bool = False,
    filter_signature: str = "",
) -> tuple[Path, int]:
    """Execute Stage 1 multi-source collection and persist incremental manifests."""
    uid = str(uni["id"])
    inc_path = work_dir / "incremental_state.json"
    state = read_json(inc_path, {})
    refresh = resolve_refresh(work_dir, state, filter_signature, force=refresh)
    snap = SimpleNamespace(
        universes={uid: dict(uni)},
        sources_by_uid={uid: [dict(s) for s in ws.sources_for(uid)]},
        candidates_by_uid={uid: []},
        capabilities_by_uid={uid: {"allowed_languages": list(allowed_languages)}},
        get=lambda k: dict(uni) if k == uid else None,
    )
    ctx = _Stage1Context(
        client=client,
        http_client=client,
        export_root=work_dir / "exports",
        snapshot=snap,
        state=state,
        observer=_NullObserver(),
        checkpoint_path=work_dir / "run_checkpoint.json",
    )
    limits = {
        "max_pages_per_source": max_pages_per_source,
        "max_depth": max_depth,
        "incremental": not refresh,
        "use_cache": not refresh,
        "rag_coupling": True,
        "graph_enabled": False,
        "allowed_languages": allowed_languages,
        "github_manifest_path": str(work_dir / "github_manifest.json"),
    }
    logger.info(
        "Stage 1 collection: pages<=%s depth<=%s incremental=%s cache=%s refresh=%s",
        max_pages_per_source, max_depth, not refresh, not refresh, refresh,
    )
    entry = run_universe(ctx, uni, ["jsonl"], limits)
    write_json(inc_path, state)
    apply_result(ws, {"runs": [entry]})
    run_id = str(entry["run"]["id"])
    return work_dir / "exports" / uid / run_id, len(entry["docs"])
