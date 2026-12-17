"""Cross-type canonical-name deduplication: one entity, one dominant type."""

from __future__ import annotations

from ...scraper.semantic.models import canonical_key
from ..models import Entity
from .name_keys import has_variant_suffix, strip_variant_suffix


def _dominance(
    entity: Entity, priority: dict[str, int], suffixes: tuple[str, ...]
) -> tuple[bool, int, int, int, int, str]:
    """Rank candidates: base name over variant, most documented, declared priority."""
    return (
        has_variant_suffix(entity.name, suffixes),
        -len(entity.facts),
        -len(entity.aliases),
        priority.get(entity.entity_type, len(priority)),
        -len(entity.name),
        entity.entity_type,
    )


def _stripped_key(
    name: str,
    articles: tuple[str, ...],
    titles: tuple[str, ...],
    suffixes: tuple[str, ...],
) -> str:
    key = canonical_key(name)
    for prefix_list in (articles, titles):
        for token in prefix_list:
            pref = f"{token} "
            if key.startswith(pref) and len(key) > len(pref) + 2:
                key = key[len(pref) :]
                break
    return strip_variant_suffix(key, suffixes)


def dedupe_cross_type(
    entities: list[Entity],
    type_priority: tuple[str, ...] = (),
    *,
    articles: tuple[str, ...] = (),
    titles: tuple[str, ...] = (),
    variant_suffixes: tuple[str, ...] = (),
) -> tuple[list[Entity], dict[str, str]]:
    """Fuse entities sharing one canonical name into the most documented type."""
    priority = {name: index for index, name in enumerate(type_priority)}
    by_name: dict[str, list[Entity]] = {}
    out: list[Entity] = []
    id_map: dict[str, str] = {}
    for ent in entities:
        key = _stripped_key(ent.name, articles, titles, variant_suffixes)
        if not key:
            out.append(ent)
            continue
        by_name.setdefault(key, []).append(ent)
    for key, group in by_name.items():
        if len(group) == 1:
            out.extend(group)
            continue
        group.sort(key=lambda e: _dominance(e, priority, variant_suffixes))
        winner = group[0]
        aliases = list(winner.aliases)
        attrs = dict(winner.attributes)
        facts = list(winner.facts)
        seen_alias = {canonical_key(a) for a in aliases} | {key}
        seen_fact = {(canonical_key(f.statement), f.source_id) for f in facts}
        for loser in group[1:]:
            id_map[loser.id] = winner.id
            for surface in [loser.name, *loser.aliases]:
                ak = canonical_key(surface)
                if ak and ak not in seen_alias:
                    seen_alias.add(ak)
                    aliases.append(surface)
            for attr_k, attr_v in loser.attributes.items():
                attrs.setdefault(attr_k, attr_v)
            for fact in loser.facts:
                fk = (canonical_key(fact.statement), fact.source_id)
                if fk not in seen_fact:
                    seen_fact.add(fk)
                    facts.append(fact)
        out.append(
            Entity(winner.id, winner.name, winner.entity_type, aliases, attrs, facts)
        )
    return out, id_map
