"""JSON persistence for workshop settings."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..storage import read_json, write_json
from .models import DEFAULT_OUTPUT_FORMATS, Settings

_DEFAULTS: dict[str, Any] = {
    "min_relevance": 60,
    "output_formats": DEFAULT_OUTPUT_FORMATS,
    "rag_coupling": True,
    "max_pages_per_source": 25,
    "max_depth": 1,
    "same_host_only": True,
    "use_cache": True,
    "incremental": True,
    "expand_manifests": True,
    "max_manifest_urls": 50,
    "allowed_languages": ("en",),
    "discovery_sitemaps": True,
    "discovery_feeds": True,
    "discovery_web_search": False,
    "discovery_web_search_url": "",
    "discovery_git": False,
    "discovery_wiki": True,
    "discovery_max_candidates": 30,
    "discovery_git_token": "",
    "review_child_pages": True,
    "use_playwright": False,
    "max_concurrency": 4,
    "per_host_concurrency": 2,
    "per_host_delay": 0.2,
    "max_retries": 2,
    "graph_enabled": True,
    "graph_api_enabled": False,
    "graph_api_host": "127.0.0.1",
    "graph_api_port": 8765,
}
_BOOL_FIELDS = (
    "rag_coupling", "same_host_only", "use_cache", "incremental", "expand_manifests",
    "discovery_sitemaps", "discovery_feeds", "discovery_web_search", "discovery_git",
    "discovery_wiki", "review_child_pages", "use_playwright", "graph_enabled",
    "graph_api_enabled",
)
_INT_FIELDS = (
    "min_relevance", "max_pages_per_source", "max_depth", "max_manifest_urls",
    "discovery_max_candidates", "max_concurrency", "per_host_concurrency",
    "max_retries", "graph_api_port",
)


class SettingsStore:
    """Load and save settings under the v1 data directory."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> Settings:
        p = read_json(self.path, {})
        kw: dict[str, Any] = {k: bool(p.get(k, _DEFAULTS[k])) for k in _BOOL_FIELDS}
        kw.update({k: int(p.get(k, _DEFAULTS[k])) for k in _INT_FIELDS})
        langs = tuple(
            str(c).strip().lower()[:2]
            for c in p.get("allowed_languages", ["en"]) if str(c).strip()
        ) or ("en",)
        kw["allowed_languages"] = langs
        kw["output_formats"] = tuple(p.get("output_formats", DEFAULT_OUTPUT_FORMATS))
        kw["discovery_seeds"] = tuple(
            str(x) for x in p.get("discovery_seeds", []) if str(x).strip()
        )
        kw["discovery_wiki_api_urls"] = tuple(
            str(u) for u in p.get("discovery_wiki_api_urls", []) if str(u).strip()
        )
        hdrs = p.get("discovery_web_search_headers")
        kw["discovery_web_search_headers"] = _pairs(hdrs)
        kw["discovery_web_search_url"] = str(p.get("discovery_web_search_url", ""))
        kw["discovery_git_token"] = str(p.get("discovery_git_token", ""))
        kw["per_host_delay"] = float(p.get("per_host_delay", 0.2))
        kw["graph_api_host"] = str(p.get("graph_api_host", "127.0.0.1"))
        return Settings(**kw)

    def save(self, settings: Settings) -> None:
        raw = asdict(settings)
        for key in (
            "output_formats", "discovery_seeds",
            "discovery_wiki_api_urls", "allowed_languages",
        ):
            raw[key] = list(raw.get(key) or ())
        raw["discovery_web_search_headers"] = [
            list(pair) for pair in settings.discovery_web_search_headers
        ]
        write_json(self.path, raw)


def _pairs(value: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, list):
        return ()
    out: list[tuple[str, str]] = []
    for item in value:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            k, v = str(item[0]).strip(), str(item[1]).strip()
        elif isinstance(item, dict):
            k, v = str(item.get("key", "")).strip(), str(item.get("value", "")).strip()
        else:
            continue
        if k:
            out.append((k, v))
    return tuple(out)
