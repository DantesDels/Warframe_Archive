"""Pure helpers for generic language and off-topic purge decisions."""

from __future__ import annotations

from contextlib import nullcontext
from typing import Any, cast
from urllib.parse import urlparse

from .crawl_filter import (
    is_generalist_domain,
    keep_crawl_url,
    matches_universe_topic,
)
from .language import (
    canonical_locale_url_key,
    detect_url_locale,
    is_url_language_allowed,
)

_NOISY_SUBDOMAINS = ("store.", "support.", "www-static.", "forums.")


def _batch(workspace: Any) -> Any:
    return workspace.batch_save() if hasattr(workspace, "batch_save") else nullcontext()


def _root_domain(host: str) -> str:
    parts = [p for p in host.split(".") if p]
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def _universe_keywords(workspace: Any, universe_id: str) -> list[str]:
    uni = workspace.get(universe_id) if hasattr(workspace, "get") else None
    raw = (
        " ".join(str(uni.get(f, "")) for f in ("name", "slug", "id"))
        if isinstance(uni, dict) else universe_id
    )
    words = [
        w.strip().lower() for w in raw.replace("-", " ").split() if len(w.strip()) >= 3
    ]
    return list(dict.fromkeys(words)) or [universe_id.strip().lower()]


def _approved_hosts(
    workspace: Any, universe_id: str, langs: tuple[str, ...]
) -> set[str]:
    hosts: set[str] = set()
    for key in ("sources", "candidates"):
        for item in cast(list[dict[str, Any]], workspace.data.get(key, [])):
            if str(item.get("universeId")) != universe_id or str(
                item.get("discoveredBy")
            ) in {"manifest_review", "keywords"}:
                continue
            loc = str(item.get("location", "")).strip()
            host = (urlparse(loc).hostname or "").lower().removeprefix("www.")
            if host and is_url_language_allowed(loc, langs):
                hosts.add(host)
                if not is_generalist_domain(host):
                    hosts.add(_root_domain(host))
    return hosts


def _filter_items(
    items: list[dict[str, Any]], uid: str, langs: tuple[str, ...],
    hosts: set[str], keywords: list[str],
) -> tuple[list[dict[str, Any]], int]:
    other = [i for i in items if str(i.get("universeId")) != uid]
    target = sorted(
        (i for i in items if str(i.get("universeId")) == uid),
        key=lambda i: (
            0 if str(i.get("discoveredBy")) != "manifest_review" else 1,
            0 if detect_url_locale(str(i.get("location", ""))) in langs else 1,
        ),
    )
    kept: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()
    primary_lang = langs[0] if langs else "en"
    for item in target:
        loc = str(item.get("location", "")).strip()
        host = (urlparse(loc).hostname or "").lower().removeprefix("www.")
        if not loc or not is_url_language_allowed(loc, langs):
            continue
        if is_generalist_domain(loc) and not matches_universe_topic(
            loc, str(item.get("title", "")), keywords
        ):
            continue
        if str(item.get("discoveredBy")) == "manifest_review":
            same_root = not is_generalist_domain(host) and _root_domain(host) in hosts
            bad_sub = host.startswith(_NOISY_SUBDOMAINS)
            if (
                bad_sub
                or (hosts and host and host not in hosts and not same_root)
                or not keep_crawl_url(loc, "", allowed_languages=langs)
            ):
                continue
        loc_lang = detect_url_locale(loc) or primary_lang
        dedupe_key = (canonical_locale_url_key(loc), loc_lang)
        if dedupe_key not in seen_keys:
            seen_keys.add(dedupe_key)
            kept.append(item)
    return other + kept, len(target) - len(kept)
