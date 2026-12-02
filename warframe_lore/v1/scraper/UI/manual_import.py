"""Normalization, kind inference and workspace insertion for manual imports."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from ..slugs import slugify

_DOMAIN_RE = re.compile(r"^[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?::\d+)?(?:/.*)?$")
_WIN_PATH_RE = re.compile(r"^[a-zA-Z]:[\\/]|^\\\\")


def normalize_location(raw: str) -> str:
    """Trim quotes/whitespace and prepend ``https://`` to bare web URLs."""
    text = raw.strip().strip('"').strip("'").strip()
    if not text or text.lower().startswith(("http://", "https://")):
        return text
    if _WIN_PATH_RE.match(text) or text.startswith(("/", "./", "../")):
        return text
    if Path(text).exists():
        return text
    return f"https://{text}" if _DOMAIN_RE.match(text) else text


def infer_source_kind(location: str) -> str:
    """Infer the source kind from a normalized URL or local filesystem path."""
    loc = location.strip()
    low = loc.lower()
    if not low.startswith(("http://", "https://")):
        return "local_directory" if Path(loc).is_dir() else "document"
    parsed = urlparse(low)
    host, path = parsed.netloc, parsed.path
    parts = [p for p in path.strip("/").split("/") if p]
    if host in {"github.com", "www.github.com"} and len(parts) >= 2:
        return "github"
    if (
        "wiki" in host or "fandom.com" in host
        or "/api.php" in path or "category:" in path
    ):
        return "wiki"
    if path.endswith((".xml", ".rss", ".atom")) or "/feed" in path:
        return "feed"
    if "/api/" in path or path.endswith((".json", ".jsonl", ".lzma")):
        return "api"
    return "website"


def _same_loc(a: str, b: str) -> bool:
    return a.strip().rstrip("/").casefold() == b.strip().rstrip("/").casefold()


def register_manual_source(
    workspace: Any,
    universe_id: str,
    location: str,
    kind: str,
    categories: list[str] | None = None,
) -> tuple[dict[str, Any], bool]:
    """Insert a manual source at the top of the universe's sources (deduped)."""
    loc = normalize_location(location)
    for existing in cast(list[dict[str, Any]], workspace.sources_for(universe_id)):
        if _same_loc(str(existing.get("location", "")), loc):
            return existing, False
    src = cast(dict[str, Any], workspace.add_manual_source(universe_id, loc, kind=kind))
    if categories:
        src["categories"] = list(categories)
    sources = cast(list[dict[str, Any]], workspace.data.setdefault("sources", []))
    if src in sources:
        sources.remove(src)
        sources.insert(0, src)
    workspace.save()
    return src, True


def register_manual_candidate(
    workspace: Any,
    universe_id: str,
    location: str,
    kind: str,
    *,
    categories: list[str] | None = None,
    promote: bool = False,
) -> tuple[dict[str, Any], bool]:
    """Insert a manual candidate at the top of the universe's candidates (deduped)."""
    loc = normalize_location(location)
    cands = cast(list[dict[str, Any]], workspace.data.setdefault("candidates", []))
    for existing in cands:
        if str(existing.get("universeId")) == universe_id and _same_loc(
            str(existing.get("location", "")), loc
        ):
            return existing, False
    base = slugify(loc).replace("-", "")[:24] or "manuel"
    cid = str(workspace._unique_id(f"cand-{base}"))
    title = _title_from_location(loc)
    item: dict[str, Any] = {
        "id": cid, "universeId": universe_id, "kind": kind, "location": loc,
        "title": title, "score": 1.0, "proof": "Ajout manuel depuis l'interface",
        "discoveredBy": "manuel", "status": "active" if promote else "proposed",
        "forceUpdate": False, "scoreBreakdown": {}, "metadata": {},
    }
    if categories:
        item["metadata"]["categories"] = list(categories)
    cands.insert(0, item)
    if promote:
        register_manual_source(workspace, universe_id, loc, kind, categories)
    else:
        workspace.save()
    return item, True


def _title_from_location(location: str) -> str:
    if location.lower().startswith(("http://", "https://")):
        parsed = urlparse(location)
        tail = parsed.path.rstrip("/").rsplit("/", 1)[-1].replace("_", " ").strip()
        return tail or parsed.netloc
    return Path(location).name or location
