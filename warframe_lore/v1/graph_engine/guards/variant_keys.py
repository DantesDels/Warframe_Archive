"""Declarative trailing variant/tier suffix stripping for entity fusion."""

from __future__ import annotations

import re

from ...scraper.semantic.models import canonical_key

_ROMAN_OR_NUM_RE = re.compile(r"^(?:[ivx]{1,4}|\d+)$")
_MODEL_PREFIXES = frozenset(
    {
        "mark",
        "mk",
        "model",
        "type",
        "ver",
        "version",
        "series",
    }
)


def strip_variant_suffix(key: str, variant_suffixes: tuple[str, ...]) -> str:
    """Strip trailing edition/tier suffixes while preserving numbered wars/acts."""
    if not key or not variant_suffixes:
        return key
    sfx = frozenset(s.lower() for s in variant_suffixes)
    tokens = key.split()
    while len(tokens) >= 2:
        last = tokens[-1]
        if re.fullmatch(r"mk\d+", last):
            tokens.pop()
            continue
        if _ROMAN_OR_NUM_RE.match(last):
            if len(tokens) >= 3 and tokens[-2] in _MODEL_PREFIXES:
                tokens.pop()
                tokens.pop()
                continue
            break
        base_candidate = " ".join(tokens[:-1])
        if last in sfx and last not in _MODEL_PREFIXES and len(base_candidate) >= 3:
            tokens.pop()
            continue
        break
    candidate = " ".join(tokens)
    return candidate if len(candidate) >= 3 else key


def has_variant_suffix(name: str, variant_suffixes: tuple[str, ...]) -> bool:
    """Return True when ``name`` carries a trailing edition or tier suffix."""
    key = canonical_key(name)
    return bool(key and strip_variant_suffix(key, variant_suffixes) != key)
