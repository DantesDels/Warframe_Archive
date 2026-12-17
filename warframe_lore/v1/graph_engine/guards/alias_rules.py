"""Alias admissibility: stopwords, generic words and canonical-name theft guard."""

from __future__ import annotations

import re

from ...blueprint import Blueprint
from ...scraper.semantic.models import canonical_key
from ..models import Entity
from ..triage.record_validators import RESERVED_ARC_LABELS
from .alias_corpus import AliasCorpusIndex


def _matches_reject_pattern(surface: str, blueprint: Blueprint | None) -> bool:
    if blueprint is None:
        return False
    return any(
        re.fullmatch(pattern, surface.strip(), re.IGNORECASE)
        for pattern in blueprint.alias_reject_patterns
    )


def is_valid_alias(
    surface: str, own_key: str, blueprint: Blueprint | None
) -> bool:
    """Return True when ``surface`` is admissible as an alias of ``own_key``."""
    clean = surface.strip()
    key = canonical_key(clean)
    if (
        len(clean) < 3
        or clean.startswith(";")
        or any(ch in clean for ch in "[]<>")
        or not key
        or key == own_key
    ):
        return False
    stop = RESERVED_ARC_LABELS | (
        (blueprint.linker_stopwords | blueprint.alias_stopwords)
        if blueprint
        else frozenset()
    )
    if clean.casefold() in stop or key in stop:
        return False
    if _matches_reject_pattern(clean, blueprint):
        return False
    return not (blueprint and key in blueprint.name_titles)


def _owner_map(entities: list[Entity]) -> dict[str, set[str]]:
    owners: dict[str, set[str]] = {}
    for ent in entities:
        owner = canonical_key(ent.name)
        for alias in ent.aliases:
            alias_key = canonical_key(alias)
            if alias_key:
                owners.setdefault(alias_key, set()).add(owner)
    return owners


def _overreaches_corpus(
    alias: str, entity_name: str, corpus: AliasCorpusIndex, blueprint: Blueprint
) -> bool:
    if corpus.is_foreign_document_title(alias, entity_name):
        return True
    alias_freq = corpus.document_frequency(alias)
    name_freq = corpus.document_frequency(entity_name)
    threshold = max(
        blueprint.alias_doc_freq_floor,
        blueprint.alias_doc_freq_factor * max(1, name_freq),
    )
    return alias_freq >= threshold


def sanitize_aliases(
    entities: list[Entity],
    blueprint: Blueprint | None,
    corpus: AliasCorpusIndex | None = None,
) -> list[Entity]:
    """Drop generic aliases and aliases stealing another entity's canonical name.

    An alias exactly equal to another entity's canonical surface is theft and
    is rejected; a mere case/punctuation variant of that surface stays a valid
    same-referent deduplication signal. Corpus-aware guards reject aliases used
    by several entities or far more documents than the entity's own name.
    """
    canonical_surfaces: dict[str, str] = {}
    for ent in entities:
        ck = canonical_key(ent.name)
        if ck:
            canonical_surfaces.setdefault(ck, ent.name.strip())
    owners = _owner_map(entities)
    max_owners = blueprint.alias_max_entity_owners if blueprint else 1
    out: list[Entity] = []
    for ent in entities:
        own = canonical_key(ent.name)
        attrs = ent.attributes
        raw_role = str(attrs.get("role") or "").strip() if attrs else ""
        if raw_role and (
            canonical_key(raw_role) == own
            or (
                corpus is not None
                and " " not in raw_role
                and corpus.is_omnipresent_term(raw_role)
            )
        ):
            attrs = {k: v for k, v in attrs.items() if k != "role"}
        kept: list[str] = []
        for alias in ent.aliases:
            if not is_valid_alias(alias, own, blueprint):
                continue
            ak = canonical_key(alias)
            other = canonical_surfaces.get(ak)
            if ak != own and other is not None and not other.islower():
                continue
            if len(owners.get(ak, ())) > max_owners:
                continue
            if (
                corpus is not None
                and blueprint is not None
                and _overreaches_corpus(alias, ent.name, corpus, blueprint)
            ):
                continue
            kept.append(alias)
        out.append(
            Entity(ent.id, ent.name, ent.entity_type, kept, attrs, ent.facts)
            if (len(kept) != len(ent.aliases) or attrs is not ent.attributes)
            else ent
        )
    return out
