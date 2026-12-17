"""Canonical matching keys with article, title and variant normalization."""

from __future__ import annotations

from ...scraper.semantic.models import canonical_key
from ..models import Entity
from .variant_keys import has_variant_suffix, strip_variant_suffix

__all__ = [
    "ambiguous_character_prefixes",
    "character_prefix_subsumed",
    "entity_keys",
    "has_variant_suffix",
    "name_subsumed",
    "primary_keys",
    "strip_variant_suffix",
]


def _variants(
    key: str,
    articles: tuple[str, ...],
    titles: tuple[str, ...],
    variant_suffixes: tuple[str, ...] = (),
) -> set[str]:
    out = {key}
    for article in articles:
        prefix = f"{article} "
        if key.startswith(prefix) and len(key) > len(prefix) + 2:
            out.add(key[len(prefix) :])
    for base in list(out):
        for title in titles:
            prefix = f"{title} "
            if base.startswith(prefix) and len(base) > len(prefix) + 2:
                out.add(base[len(prefix) :])
    if variant_suffixes:
        for base in list(out):
            stripped = strip_variant_suffix(base, variant_suffixes)
            if stripped and stripped != base:
                out.add(stripped)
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
    variant_suffixes: tuple[str, ...] = (),
) -> set[str]:
    """Canonical matching keys for one entity (name, aliases, articles, variants)."""
    keys: set[str] = set()
    for surface in [entity.name, *entity.aliases]:
        key = canonical_key(surface)
        if key:
            keys |= _with_plurals(_variants(key, articles, titles, variant_suffixes))
    return keys


def primary_keys(
    entity: Entity,
    articles: tuple[str, ...] = (),
    titles: tuple[str, ...] = (),
    variant_suffixes: tuple[str, ...] = (),
) -> set[str]:
    """Matching keys derived from the canonical name only."""
    key = canonical_key(entity.name)
    if not key:
        return set()
    return _with_plurals(_variants(key, articles, titles, variant_suffixes))


def name_subsumed(short_keys: set[str], long_keys: set[str]) -> bool:
    """True when a short name is a trailing word-suffix of a longer name."""
    return any(
        len(short) >= 4 and long.endswith(f" {short}")
        for short in short_keys
        for long in long_keys
        if short != long
    )


def _is_variant_tail(tail: str, variant_suffixes: frozenset[str]) -> bool:
    tokens = tail.split()
    if not tokens or any(any(ch.isdigit() for ch in tok) for tok in tokens):
        return True
    return tokens[0] in variant_suffixes or tokens[-1] in variant_suffixes


def ambiguous_character_prefixes(
    entities: list[Entity],
    articles: tuple[str, ...],
    titles: tuple[str, ...],
    variant_suffixes: tuple[str, ...],
) -> set[str]:
    """Return single-word character prefixes claimed by 2+ distinct full names."""
    suffixes = frozenset(s.lower() for s in variant_suffixes)
    owners: dict[str, set[str]] = {}
    for ent in entities:
        if ent.entity_type != "character":
            continue
        for key in primary_keys(ent, articles, titles):
            parts = key.split()
            if len(parts) >= 2 and len(parts[0]) >= 4:
                if not _is_variant_tail(" ".join(parts[1:]), suffixes):
                    owners.setdefault(parts[0], set()).add(key)
    return {pref for pref, fulls in owners.items() if len(fulls) > 1}


def character_prefix_subsumed(
    short_keys: set[str],
    long_keys: set[str],
    variant_suffixes: tuple[str, ...],
    ambiguous_prefixes: set[str],
) -> bool:
    """True when a unique single-word given name prefixes a full character name."""
    suffixes = frozenset(s.lower() for s in variant_suffixes)
    for short in short_keys:
        if " " in short or len(short) < 4 or short in ambiguous_prefixes:
            continue
        prefix = f"{short} "
        for long in long_keys:
            if long.startswith(prefix):
                tail = long[len(prefix) :].strip()
                if tail and not _is_variant_tail(tail, suffixes):
                    return True
    return False
