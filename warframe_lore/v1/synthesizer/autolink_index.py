"""Link-index construction: linkable surfaces with canonical-name collision guard."""

from __future__ import annotations

from collections.abc import Iterable

from ..graph_engine.models import Entity
from ..scraper.semantic.models import canonical_key


def is_linkable_surface(surface: str, stopwords: frozenset[str]) -> bool:
    """Return True when a surface is long, clean and not a stopword."""
    clean = surface.strip()
    if len(clean) < 3 or "/" in clean or "\\" in clean or clean.startswith("<"):
        return False
    low = clean.casefold()
    return low not in stopwords and canonical_key(clean) not in stopwords


def surface_maps(
    entities: Iterable[Entity],
    self_name: str,
    stopwords: frozenset[str],
    cs_max_len: int,
) -> tuple[dict[str, str], dict[str, str]]:
    """Index linkable surfaces; aliases never steal another canonical name."""
    entity_list = list(entities)
    canonical_lows = {e.name.strip().casefold() for e in entity_list}
    exact_map: dict[str, str] = {}
    ci_map: dict[str, str] = {}
    self_low = self_name.strip().casefold()
    for entity in entity_list:
        own_low = entity.name.strip().casefold()
        if own_low == self_low:
            continue
        for raw_surface in [entity.name, *entity.aliases]:
            surface = raw_surface.strip()
            if not is_linkable_surface(surface, stopwords):
                continue
            low = surface.casefold()
            if low == self_low or (low != own_low and low in canonical_lows):
                continue
            if len(surface) <= cs_max_len:
                if surface[0].isupper() and surface not in exact_map:
                    exact_map[surface] = entity.name
            elif low not in ci_map:
                ci_map[low] = entity.name
    return exact_map, ci_map
