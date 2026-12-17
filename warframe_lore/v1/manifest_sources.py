"""Web/wiki source collection for UniverseManifest execution via Stage 1."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .blueprint import Blueprint
from .manifest_ingest import ingest_structured_sources
from .manifest_models import UniverseManifest
from .pipeline_stage1 import prepare_universe_sources, run_stage1_collection
from .run_defaults import DEFAULT_CRAWL_DEPTH, DEFAULT_MAX_PAGES_PER_SOURCE
from .scraper.adapters.outbound.http.client import HttpClientAdapter
from .scraper.collect.cache import FetchCache
from .scraper.UI.workspace import WorkshopWorkspace
from .stage1_refresh import filter_signature

__all__ = ["collect_web_sources", "ingest_structured_sources"]

_WEB_TYPES = frozenset({"official_site", "website", "mediawiki", "wiki", "wikipedia"})


def collect_web_sources(
    manifest: UniverseManifest, work_dir: Path, http_client: Any,
    *, blueprint: Blueprint | None = None, refresh: bool = False,
) -> Path:
    """Collect web/wiki/official sources declared in ``manifest`` via Stage 1."""
    web_specs = [s for s in manifest.sources if s.url and s.source_type in _WEB_TYPES]
    ws = WorkshopWorkspace(path=work_dir / "workspace.json")
    target = manifest.universe_name.casefold()
    uni = next(
        (u for u in ws.universes() if str(u.get("name", "")).casefold() == target),
        None,
    ) or ws.create(manifest.universe_name)
    client = http_client or HttpClientAdapter(cache=FetchCache(work_dir / "cache"))
    prepare_universe_sources(
        ws, uni, [s.url for s in web_specs], False, ("en", "fr"), client
    )
    by_url = {s.url.rstrip("/").casefold(): s for s in web_specs}
    manifest_keys = (
        "priority_categories", "priority_paths", "exclude_paths", "modalities",
    )
    for src in ws.sources_for(str(uni["id"])):
        spec = by_url.get(str(src.get("location", "")).rstrip("/").casefold())
        if spec:
            for key in manifest_keys:
                if vals := getattr(spec, key, None):
                    src[key] = list(vals)
    ws.save()
    max_d = max((s.crawl_depth for s in web_specs), default=DEFAULT_CRAWL_DEPTH)
    max_p = max(
        (s.max_pages for s in web_specs), default=DEFAULT_MAX_PAGES_PER_SOURCE
    )
    export_dir, _n = run_stage1_collection(
        ws, uni, work_dir, ("en", "fr"), max_p, max_d, client,
        refresh=refresh, filter_signature=filter_signature(blueprint),
    )
    return export_dir
