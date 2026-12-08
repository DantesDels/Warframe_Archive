"""Declarative type guards reclassifying mistyped entities before exclusions."""

from __future__ import annotations

import re

from ...blueprint import Blueprint


def apply_type_guards(
    name: str, etype: str, summary: str, blueprint: Blueprint | None
) -> str:
    """Return the guarded entity type for ``name``/``summary`` (first match wins)."""
    if blueprint is None:
        return etype
    for guard in blueprint.type_guards:
        if guard.from_type and guard.from_type != etype:
            continue
        if guard.to_type not in blueprint.entity_types:
            continue
        if any(re.search(p, name, re.IGNORECASE) for p in guard.name_patterns):
            return guard.to_type
        if summary and any(
            re.search(p, summary, re.IGNORECASE) for p in guard.summary_patterns
        ):
            return guard.to_type
    return etype
