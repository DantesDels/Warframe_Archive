"""Alias admissibility: stopwords, generic words and canonical-name theft guard."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...scraper.semantic.models import canonical_key
from ..models import Entity
from ..triage.record_validators import RESERVED_ARC_LABELS


def is_valid_alias(
    surface: str, own_key: str, blueprint: Blueprint | None
) -> bool:
    """Return True when ``surface`` is admissible as an alias of ``own_key``."""
    clean = surface.strip()
    key = canonical_key(clean)
    if len(clean) < 3 or clean.startswith(";") or not key or key == own_key:
        return False
    stop = RESERVED_ARC_LABELS | (
        (blueprint.linker_stopwords | blueprint.alias_stopwords)
        if blueprint
        else frozenset()
    )
    if clean.casefold() in stop or key in stop:
        return False
    return not (blueprint and key in blueprint.name_titles)


def sanitize_aliases(
    entities: list[Entity], blueprint: Blueprint | None
) -> list[Entity]:
    """Drop generic aliases and aliases stealing another entity's canonical name.

    An alias exactly equal to another entity's canonical surface is theft and
    is rejected; a mere case/punctuation variant of that surface stays a valid
    same-referent deduplication signal.
    """
    canonical_surfaces: dict[str, str] = {}
    for ent in entities:
        ck = canonical_key(ent.name)
        if ck:
            canonical_surfaces.setdefault(ck, ent.name.strip())
    out: list[Entity] = []
    for ent in entities:
        own = canonical_key(ent.name)
        kept: list[str] = []
        for alias in ent.aliases:
            if not is_valid_alias(alias, own, blueprint):
                continue
            ak = canonical_key(alias)
            other = canonical_surfaces.get(ak)
            if ak != own and other is not None and alias.strip() == other:
                continue
            kept.append(alias)
        out.append(
            Entity(ent.id, ent.name, ent.entity_type, kept, ent.attributes, ent.facts)
            if len(kept) != len(ent.aliases)
            else ent
        )
    return out
