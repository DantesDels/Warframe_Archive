"""Cross-type canonical-name deduplication: one entity, one dominant type."""

from __future__ import annotations

from ...scraper.semantic.models import canonical_key
from ..models import Entity


def dedupe_cross_type(entities: list[Entity]) -> tuple[list[Entity], dict[str, str]]:
    """Fuse entities sharing one canonical name into the most documented type."""
    by_name: dict[str, list[Entity]] = {}
    out: list[Entity] = []
    id_map: dict[str, str] = {}
    for ent in entities:
        key = canonical_key(ent.name)
        if not key:
            out.append(ent)
            continue
        by_name.setdefault(key, []).append(ent)
    for key, group in by_name.items():
        if len(group) == 1:
            out.extend(group)
            continue
        group.sort(
            key=lambda e: (-len(e.facts), -len(e.aliases), -len(e.name), e.entity_type)
        )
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
