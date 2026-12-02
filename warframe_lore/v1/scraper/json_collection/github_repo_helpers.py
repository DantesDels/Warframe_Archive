"""HTTP, URL-parsing and download helpers for generic GitHub repository crawling."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..ports.outbound.sources import CollectedPage, ConnectorContext

DATA_EXTS = frozenset({
    ".md", ".markdown", ".json", ".jsonl", ".yaml", ".yml", ".csv", ".txt",
})
_CONTENT_TYPES = {
    ".json": "application/json",
    ".jsonl": "application/x-ndjson",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".csv": "text/csv",
}


def parse_repo_url(source: dict[str, Any]) -> tuple[str, str, str, str]:
    """Extract ``(owner, repo, ref, start_path)`` from a GitHub source dict."""
    loc = str(source.get("location", "")).strip()
    ref = str(source.get("ref") or "").strip()
    sub = str(source.get("path") or "").strip("/")
    parts = [p for p in urlparse(loc).path.strip("/").split("/") if p]
    if len(parts) < 2:
        return "", "", ref, sub
    owner, repo = parts[0], parts[1].removesuffix(".git")
    if len(parts) >= 4 and parts[2] in {"tree", "blob"}:
        ref = ref or parts[3]
        sub = sub or "/".join(parts[4:])
    return owner, repo, ref, sub


def github_headers(source: dict[str, Any], ctx: ConnectorContext) -> dict[str, str]:
    """Build GitHub API request headers including ``GITHUB_TOKEN`` when available."""
    token = (
        str(source.get("token") or "").strip()
        or str(ctx.limits.get("discovery_git_token") or "").strip()
        or os.environ.get("GITHUB_TOKEN", "").strip()
    )
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def list_repo_contents(
    ctx: ConnectorContext, owner: str, repo: str, path: str,
    ref: str, headers: dict[str, str],
) -> list[dict[str, Any]]:
    """Call GitHub ``contents`` endpoint for one directory or file."""
    api = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}".rstrip("/")
    if ref:
        api = f"{api}?ref={ref}"
    resp = ctx.client.get(api, headers=headers, use_cache=False)
    if int(getattr(resp, "status", 0)) != 200:
        return []
    data = json.loads(bytes(getattr(resp, "content", b"")).decode("utf-8", "replace"))
    if isinstance(data, dict):
        return [data]
    if not isinstance(data, list):
        return []
    return [row for row in data if isinstance(row, dict)]


def download_repo_item(
    ctx: ConnectorContext, owner: str, repo: str, ref: str,
    item: dict[str, Any], mirror: str, headers: dict[str, str],
) -> CollectedPage | None:
    """Download one GitHub file (directly or via mirror) into a CollectedPage."""
    ipath = str(item.get("path") or "")
    name = str(item.get("name") or Path(ipath).name)
    raw_url = (
        mirror.format(
            path=ipath, filename=name, repo=f"{owner}/{repo}", ref=ref or "HEAD"
        )
        if mirror
        else str(item.get("download_url") or "")
    )
    if not raw_url:
        return None
    resp = ctx.client.get(raw_url, headers=headers, use_cache=True)
    if int(getattr(resp, "status", 0)) != 200:
        return None
    body = bytes(getattr(resp, "content", b"")).decode("utf-8", "replace").strip()
    if not body:
        return None
    ext = Path(ipath).suffix.lower()
    html_url = str(item.get("html_url") or raw_url)
    return CollectedPage(
        title=f"{repo}/{ipath}",
        url=html_url,
        content=body,
        content_type=_CONTENT_TYPES.get(ext, "text/plain"),
        metadata={
            "connector": "github_repo",
            "repo": f"{owner}/{repo}",
            "path": ipath,
            "sha": str(item.get("sha") or ""),
            "download_url": raw_url,
            "etag": str((getattr(resp, "headers", {}) or {}).get("etag", "")),
        },
    )
