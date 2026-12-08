"""Category member pagination helper prioritizing core articles over subpages."""

from __future__ import annotations

from typing import Any, cast

from .....observability.progress import stop_requested
from .....ports.outbound.sources import ConnectorContext
from ..mediawiki_api import get_json, parse_json

_SKIP_SUBCAT_TOKENS = (
    "mods", "skins", "cosmetics", "glyphs", "sigils", "emotes", "palettes",
    "bundles", "patch history", "update ", "stubs", "disambiguation",
    "templates", "files", "images", "videos", "audio", "users", "blog",
    "quest items", "quest rewards", "weapons", "enemies", "mechanics",
    "abilities", "damage", "status effects", "resources", "achievements",
    "merchandise", "trailers", "community",
)
_SKIP_TITLE_SUFFIXES = (
    "/patch history",
    "/media",
    "/main",
    "/sectionlist",
    "/gallery",
)
_SATELLITE_SUBPAGE_TOKENS = (
    "/quotes",
    "/transcript",
    "/trivia",
    "/history",
    "/audio",
)


def walk_category(
    ctx: ConnectorContext, api: str, cat: str, depth: int, max_depth: int,
    max_pages: int, core: list[str], sat: list[str], seen: set[str],
    queue: list[tuple[str, int]],
) -> None:
    """Walk one MediaWiki category page list and separate core vs satellite titles."""
    cont: str | None = None
    while len(core) < max_pages and not stop_requested(ctx.limits):
        params: dict[str, str | int] = {
            "action": "query", "list": "categorymembers", "cmtitle": cat,
            "cmlimit": str(min(500, max_pages - len(core) + 50)), "format": "json",
        }
        if cont:
            params["cmcontinue"] = cont
        data = parse_json(get_json(ctx, api, params).content)
        query = cast(dict[str, Any], data.get("query", {}))
        members = cast(list[dict[str, Any]], query.get("categorymembers", []))
        for item in members:
            ns = int(item.get("ns", 0) or 0)
            name = str(item.get("title", "") or "").strip()
            low = name.lower()
            if ns == 0 and name and name not in seen and not low.endswith(
                _SKIP_TITLE_SUFFIXES
            ):
                seen.add(name)
                is_sat = (
                    "/" in name
                    or low.startswith("list of ")
                    or low.endswith(_SATELLITE_SUBPAGE_TOKENS)
                )
                if is_sat:
                    sat.append(name)
                else:
                    core.append(name)
                    if len(core) >= max_pages:
                        return
            elif (
                ns == 14
                and depth < min(max_depth, 2)
                and name
                and not any(tok in low for tok in _SKIP_SUBCAT_TOKENS)
            ):
                queue.append((name, depth + 1))
        cont_map = cast(dict[str, Any], data.get("continue", {}))
        cont = str(cont_map.get("cmcontinue") or "") or None
        if not cont:
            break
