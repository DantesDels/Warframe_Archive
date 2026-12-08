"""Canonical matching keys with article/title normalization for entity fusion."""

from __future__ import annotations

from ...scraper.semantic.models import canonical_key
from ..models import Entity


def _variants(
    key: str, articles: tuple[str, ...], titles: tuple[str, ...]
) -> set[str]:
    out = {key}
    for article in articles:
        prefix = f"{article} "
        if key.startswith(prefix) and len(key) > len(prefix) + 2:
            out.add(key[len(prefix):])
    for base in list(out):
        for title in titles:
            prefix = f"{title} "
            if base.startswith(prefix) and len(base) > len(prefix) + 2:
                out.add(base[len(prefix):])
    return out


def _with_plurals(keys: set[str]) -> set[str]:
    out = set(keys)
    for key in keys:
        if len(key) > 4 and key.endswith("s"):
            out.add(key[:-1])
    return out


def entity_keys(
    entity: Entity,
    articles: tuple[str, ...] = (),
    titles: tuple[str, ...] = (),
) -> set[str]:
    """Canonical matching keys for one entity (name, aliases, plurals, articles)."""
    keys: set[str] = set()
    for surface in [entity.name, *entity.aliases]:
        key = canonical_key(surface)
        if key:
            keys |= _with_plurals(_variants(key, articles, titles))
    return keys


def primary_keys(
    entity: Entity,
    articles: tuple[str, ...] = (),
    titles: tuple[str, ...] = (),
) -> set[str]:
    """Matching keys derived from the canonical name only."""
    key = canonical_key(entity.name)
    return _with_plurals(_variants(key, articles, titles)) if key else set()


def name_subsumed(short_keys: set[str], long_keys: set[str]) -> bool:
    """True when a short name is a trailing word-suffix of a longer name."""
    return any(
        len(short) >= 4 and long.endswith(f" {short}")
        for short in short_keys
        for long in long_keys
        if short != long
    )
