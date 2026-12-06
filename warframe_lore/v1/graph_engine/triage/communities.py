"""Community labeling and same-arc Louvain cluster fusion helpers."""

from __future__ import annotations

import re
from collections import Counter

from ...scraper.semantic.models import canonical_key
from ..graph import Community, KnowledgeGraph

_CHUNK_REF_RE = re.compile(r"^[\W_]*c\d+[\W_]*$", re.IGNORECASE)


def _valid_arc(val: str) -> str:
    clean = val.strip(" ;,")
    return "" if (not clean or _CHUNK_REF_RE.match(clean)) else clean


def community_label(
    graph: KnowledgeGraph, member_ids: list[str], centrality: dict[str, float]
) -> str:
    """Select the dominant arc/era label or highest-centrality pivot name."""
    arcs: Counter[str] = Counter()
    members = set(member_ids)
    for entity_id in member_ids:
        entity = graph.entities.get(entity_id)
        if entity:
            arcs.update(a for f in entity.facts if (a := _valid_arc(f.arc_or_context)))
            if era := _valid_arc(str(entity.attributes.get("era") or "")):
                arcs[era] += 1
    for relation in graph.relations:
        in_group = (
            relation.source_id_entity in members
            and relation.target_id_entity in members
        )
        if in_group and (r_arc := _valid_arc(relation.arc_or_context)):
            arcs[r_arc] += 1
    if arcs:
        return min(arcs, key=lambda arc: (-arcs[arc], arc))
    pivot = max(member_ids, key=lambda eid: (centrality.get(eid, 0.0), eid))
    return graph.entities[pivot].name


def merge_same_arc_communities(
    raw_groups: list[tuple[str, list[str]]],
) -> list[Community]:
    """Fuse micro-communities sharing the same canonical arc or era label."""
    merged_order: list[str] = []
    by_key: dict[str, tuple[str, set[str]]] = {}
    for label, members in raw_groups:
        lkey = canonical_key(label) or label
        if lkey not in by_key:
            merged_order.append(lkey)
            by_key[lkey] = (label, set(members))
        else:
            by_key[lkey][1].update(members)
    return [
        Community(id=idx, label=by_key[k][0], entity_ids=sorted(by_key[k][1]))
        for idx, k in enumerate(merged_order)
    ]
