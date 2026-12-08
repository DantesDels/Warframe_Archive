"""Topological/era event ordering and causal neighborhood extraction."""

from __future__ import annotations

from ...graph_engine.graph import KnowledgeGraph
from ...graph_engine.models import Entity
from ...graph_engine.triage.record_validators import clean_arc_or_era_label

FORWARD_TYPES = frozenset({"PRECEDES", "TRIGGERS"})
REVERSE_TYPES = frozenset({"CONSEQUENCE_OF", "SUCCEEDS"})


def sort_events_chronologically(graph: KnowledgeGraph) -> list[Entity]:
    """Order event entities using explicit order/date hints and causal DAG edges."""
    events = [e for e in graph.entities.values() if e.entity_type == "event"]
    if len(events) <= 1:
        return events
    ev_ids = {e.id for e in events}
    succ: dict[str, set[str]] = {e.id: set() for e in events}
    indeg: dict[str, int] = {e.id: 0 for e in events}
    for rel in graph.relations:
        s, t, rtype = rel.source_id_entity, rel.target_id_entity, rel.relation_type
        if s not in ev_ids or t not in ev_ids or s == t:
            continue
        first, second = (t, s) if rtype in REVERSE_TYPES else (s, t)
        if rtype in FORWARD_TYPES | REVERSE_TYPES and second not in succ[first]:
            succ[first].add(second)
            indeg[second] += 1
    by_id = {e.id: e for e in events}
    ready = sorted(
        (eid for eid, d in indeg.items() if d == 0), key=lambda i: _key(by_id[i])
    )
    ordered: list[Entity] = []
    while ready:
        cur = ready.pop(0)
        ordered.append(by_id[cur])
        for nxt in sorted(succ[cur], key=lambda i: _key(by_id[i])):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
        ready.sort(key=lambda i: _key(by_id[i]))
    seen = {e.id for e in ordered}
    ordered.extend(sorted((e for e in events if e.id not in seen), key=_key))
    return ordered


def event_links(
    graph: KnowledgeGraph, eid: str
) -> tuple[list[str], list[str], list[str], list[str], list[str]]:
    """Return ``(causes, effects, parallel, actors, factions)`` wikilink lists."""
    causes: list[str] = []
    effects: list[str] = []
    parallel: list[str] = []
    actors: list[str] = []
    factions: list[str] = []
    for r in graph.neighbors(eid):
        out = r.source_id_entity == eid
        oid = r.target_id_entity if out else r.source_id_entity
        other = graph.entities.get(oid)
        if other is None:
            continue
        link = f"[[{other.name}]]"
        if r.relation_type == "SIMULTANEOUS_WITH" and link not in parallel:
            parallel.append(link)
        elif (out and r.relation_type in FORWARD_TYPES) or (
            not out and r.relation_type in REVERSE_TYPES
        ):
            if other.entity_type == "event" and link not in effects:
                effects.append(link)
        elif (not out and r.relation_type in FORWARD_TYPES) or (
            out and r.relation_type in REVERSE_TYPES
        ):
            if other.entity_type == "event" and link not in causes:
                causes.append(link)
        if other.entity_type == "character" and link not in actors:
            actors.append(link)
        elif other.entity_type == "faction" and link not in factions:
            factions.append(link)
    return causes, effects, parallel, actors, factions


def _key(entity: Entity) -> tuple[int, str, str]:
    raw_order = entity.attributes.get("order")
    try:
        num = int(str(raw_order))
    except (TypeError, ValueError):
        num = 999_999
    era = (
        clean_arc_or_era_label(str(entity.attributes.get("era") or ""))
        or clean_arc_or_era_label(str(entity.attributes.get("date") or ""))
        or "zzz"
    )
    return (num, era.casefold(), entity.name.casefold())
