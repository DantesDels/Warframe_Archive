"""Community labeling and same-arc Louvain cluster fusion helpers."""

from __future__ import annotations

import re
from collections import Counter

from ...scraper.semantic.models import canonical_key
from ..graph import Community, KnowledgeGraph
from .record_validators import clean_arc_or_era_label

_ARC_PREFIX_RE = re.compile(
    r"^(?:arc|era|ere|quest|quete|story|the|le|la|les|l)\s+",
    re.IGNORECASE,
)


def _arc_merge_key(label: str) -> str:
    base = canonical_key(label)
    trimmed = _ARC_PREFIX_RE.sub("", base).strip()
    return trimmed if len(trimmed) >= 3 else (base or label)


def community_label(
    graph: KnowledgeGraph, member_ids: list[str], centrality: dict[str, float]
) -> str:
    """Select the dominant validated arc/era label or highest-centrality pivot name."""
    arcs: Counter[str] = Counter()
    members = set(member_ids)
    has_edge = any(bool(graph.neighbors(eid)) for eid in member_ids)
    if has_edge or len(member_ids) >= 2:
        for entity_id in member_ids:
            entity = graph.entities.get(entity_id)
            if entity:
                arcs.update(
                    a
                    for f in entity.facts
                    if (a := clean_arc_or_era_label(f.arc_or_context))
                )
                if era := clean_arc_or_era_label(
                    str(entity.attributes.get("era") or "")
                ):
                    arcs[era] += 1
        for relation in graph.relations:
            in_group = (
                relation.source_id_entity in members
                and relation.target_id_entity in members
            )
            if in_group and (r_arc := clean_arc_or_era_label(relation.arc_or_context)):
                arcs[r_arc] += 2
    if arcs:
        return min(arcs, key=lambda arc: (-arcs[arc], arc))
    pivot = max(member_ids, key=lambda eid: (centrality.get(eid, 0.0), eid))
    return graph.entities[pivot].name


def merge_same_arc_communities(
    raw_groups: list[tuple[str, list[str]]],
) -> list[Community]:
    """Fuse micro-communities sharing the same normalized canonical arc label."""
    merged_order: list[str] = []
    by_key: dict[str, tuple[str, set[str]]] = {}
    for label, members in raw_groups:
        lkey = _arc_merge_key(label)
        if lkey not in by_key:
            merged_order.append(lkey)
            by_key[lkey] = (label, set(members))
        else:
            by_key[lkey][1].update(members)
    return [
        Community(id=idx, label=by_key[k][0], entity_ids=sorted(by_key[k][1]))
        for idx, k in enumerate(merged_order)
    ]
