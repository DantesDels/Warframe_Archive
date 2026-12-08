"""MediaWiki title discovery: hub links and recursive category traversal."""

from __future__ import annotations

from typing import Any, cast

from .....observability.progress import stop_requested
from .....ports.outbound.sources import ConnectorContext
from ..mediawiki_api import get_json, parse_json
from .category_walk import walk_category

_CATEGORY_PREFIXES = (
    "category:",
    "catégorie:",
    "categorie:",
    "kategorie:",
    "categoría:",
)


def is_category_title(title: str) -> bool:
    """Return True when ``title`` names a MediaWiki category."""
    return title.strip().lower().startswith(_CATEGORY_PREFIXES)


def mainpage_links(
    ctx: ConnectorContext, api: str, title: str, limit: int
) -> list[str]:
    """Return namespace-0 linked titles from a hub or main page."""
    if not title or limit <= 0:
        return []
    params: dict[str, str | int] = {
        "action": "query", "prop": "links", "titles": title,
        "plnamespace": "0", "pllimit": str(min(500, limit)), "format": "json",
    }
    try:
        data = parse_json(get_json(ctx, api, params).content)
    except InterruptedError:
        raise
    except Exception:
        return []
    out: list[str] = []
    q_pages = cast(dict[str, Any], data.get("query", {})).get("pages", {})
    for page in _iter_pages(q_pages):
        for link in cast(list[dict[str, Any]], page.get("links") or []):
            if (name := str(link.get("title", "") or "").strip()) and name not in out:
                out.append(name)
                if len(out) >= limit:
                    return out
    return out


def category_members(
    ctx: ConnectorContext, api: str, category: str,
    max_pages: int, *, max_depth: int = 2,
) -> list[str]:
    """Recursively list namespace-0 titles, prioritizing core articles over subpages."""
    seen_cats: set[str] = set()
    seen: set[str] = set()
    core_titles: list[str] = []
    sat_titles: list[str] = []
    clean = category.strip()
    queue = [(clean if is_category_title(clean) else f"Category:{clean}", 0)]
    while queue and len(core_titles) < max_pages and not stop_requested(ctx.limits):
        cat, depth = queue.pop(0)
        if cat.lower() not in seen_cats:
            seen_cats.add(cat.lower())
            walk_category(
                ctx, api, cat, depth, max_depth, max_pages,
                core_titles, sat_titles, seen, queue,
            )
    return (core_titles + sat_titles)[:max_pages]


def _iter_pages(pages: Any) -> list[dict[str, Any]]:
    if isinstance(pages, dict):
        return [p for p in pages.values() if isinstance(p, dict)]
    return [p for p in pages if isinstance(p, dict)] if isinstance(pages, list) else []
