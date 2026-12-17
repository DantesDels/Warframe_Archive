"""Generic GitHub repository connector (contents API, mirrors, GITHUB_TOKEN, sha)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .....graph_engine.triage.noise_policy import is_skipped_repo_path
from ....json_collection.github_repo_helpers import (
    DATA_EXTS,
    download_repo_item,
    github_headers,
    list_repo_contents,
    parse_repo_url,
)
from ....ports.outbound.sources import CollectedPage, ConnectorContext
from ....storage import read_json, write_json


class GithubRepoConnector:
    """Crawl JSON/Markdown/YAML/CSV files from any GitHub repository via API."""

    name = "github_repo"
    kinds = ("github", "git")

    def can_handle(self, source: dict[str, Any], _ctx: ConnectorContext) -> bool:
        kind = str(source.get("kind", "")).lower()
        parsed = urlparse(str(source.get("location", "")).strip())
        host = parsed.netloc.lower()
        parts = [p for p in parsed.path.strip("/").split("/") if p]
        if kind in self.kinds:
            return True
        return host in {"github.com", "www.github.com"} and len(parts) >= 2

    def collect(
        self, source: dict[str, Any], ctx: ConnectorContext
    ) -> list[CollectedPage]:
        owner, repo, ref, start_path = parse_repo_url(source)
        if not owner or not repo:
            return []
        headers = github_headers(source, ctx)
        max_pages = max(1, int(ctx.limits.get("max_pages_per_source", 100)))
        max_depth = max(0, int(ctx.limits.get("max_depth", 3)))
        mirror = str(source.get("mirror_url_template") or "").strip()
        raw_mp = source.get("manifest_path") or ctx.limits.get("github_manifest_path")
        manifest_path = Path(str(raw_mp)) if raw_mp else None
        seen_shas: dict[str, str] = (
            read_json(manifest_path, {}) if manifest_path else {}
        )
        incremental = bool(ctx.limits.get("incremental", True)) and not bool(
            source.get("forceUpdate")
        )
        queue: list[tuple[str, int]] = [(start_path, 0)]
        pages: list[CollectedPage] = []
        updated_shas = dict(seen_shas)
        while queue and len(pages) < max_pages:
            rel_path, depth = queue.pop(0)
            for item in list_repo_contents(ctx, owner, repo, rel_path, ref, headers):
                if len(pages) >= max_pages:
                    break
                itype, ipath = str(item.get("type") or ""), str(item.get("path") or "")
                if not ipath or is_skipped_repo_path(ipath):
                    continue
                if itype == "dir" and depth < max_depth:
                    queue.append((ipath, depth + 1))
                    continue
                if itype != "file" or Path(ipath).suffix.lower() not in DATA_EXTS:
                    continue
                sha, key = str(item.get("sha") or ""), f"{owner}/{repo}:{ipath}"
                if incremental and sha and seen_shas.get(key) == sha:
                    continue
                page = download_repo_item(
                    ctx, owner, repo, ref, item, mirror, headers
                )
                if page is not None:
                    pages.append(page)
                    if sha:
                        updated_shas[key] = sha
        if manifest_path is not None and updated_shas != seen_shas:
            write_json(manifest_path, updated_shas)
        return pages
