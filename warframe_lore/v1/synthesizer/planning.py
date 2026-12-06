"""Note planning: vault paths, input payloads and frontmatter fields."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..blueprint import Blueprint
from ..graph_engine.graph import KnowledgeGraph
from ..scraper.slugs import slugify
from .canvas import community_canvas, macro_canvas
from .domains import (
    chronology_plans,
    is_encyclopedic_blueprint,
    lexicon_glossary_plan,
    politics_overview_plan,
    render_domain_entity_note,
)
from .notes_macro import macro_payload, render_macro_note
from .notes_meso import community_payload, render_community_note
from .notes_micro import entity_payload


@dataclass(slots=True)
class NotePlan:
    """One planned vault file with its hashable payload and rendered body."""

    relative_path: str
    payload: dict[str, Any]
    body: str
    fields: dict[str, Any] = field(default_factory=dict)
    apply_autolink: bool = True
    self_name: str = ""
    narrative_context: dict[str, Any] | None = None
    search_names: list[str] = field(default_factory=list)
    entity_type: str = ""


def _entity_paths(graph: KnowledgeGraph, blueprint: Blueprint) -> dict[str, str]:
    paths, used = {}, set()
    for eid, ent in graph.entities.items():
        folder = blueprint.folder_for(ent.entity_type)
        path = f"{folder}/{slugify(ent.name) or eid}.md"
        if path in used:
            path = f"{folder}/{slugify(ent.name)}-{eid[-6:]}.md"
        used.add(path)
        paths[eid] = path
    return paths


def _community_paths(
    graph: KnowledgeGraph, blueprint: Blueprint
) -> dict[int, tuple[str, str]]:
    folder, keep_one = blueprint.vault["arcs_folder"], len(graph.entities) <= 15
    paths, used = {}, set()
    for comm in graph.analysis.communities if graph.analysis else []:
        if not keep_one and len(comm.entity_ids) < 2:
            continue
        slug = slugify(comm.label) or str(comm.id)
        stem = f"{folder}/arc-{slug}"
        if stem in used:
            stem = f"{folder}/arc-{comm.id}-{slug}"
        used.add(stem)
        paths[comm.id] = (f"{stem}.md", f"{stem}.canvas")
    return paths


def _json_plan(path: str, payload: dict[str, Any]) -> NotePlan:
    txt = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    return NotePlan(path, payload, txt, apply_autolink=False)


def build_plans(graph: KnowledgeGraph, blueprint: Blueprint) -> list[NotePlan]:
    """Plan every vault file: micro, meso, macro, canvases, domains and indexes."""
    e_paths = _entity_paths(graph, blueprint)
    c_paths = _community_paths(graph, blueprint)
    plans: list[NotePlan] = []
    for eid, path in e_paths.items():
        ent, pay = graph.entities[eid], entity_payload(graph, eid, blueprint)
        body, n_ctx = render_domain_entity_note(graph, eid, blueprint)
        flds = {"id": eid, "type": ent.entity_type, "aliases": list(ent.aliases),
                "tags": [ent.entity_type], "sources_count": len(pay["sources"])}
        plans.append(NotePlan(
            path, pay, body, fields=flds, self_name=ent.name,
            narrative_context=n_ctx, search_names=[ent.name, *ent.aliases],
            entity_type=ent.entity_type,
        ))
    for comm in graph.analysis.communities if graph.analysis else []:
        if comm.id not in c_paths:
            continue
        n_path, c_path = c_paths[comm.id]
        pay = community_payload(graph, comm, blueprint, c_path)
        flds = {"id": f"community-{comm.id}", "type": "arc", "aliases": [comm.label],
                "tags": ["arc"], "sources_count": len(pay["sources"])}
        c_body = render_community_note(graph, comm, blueprint, c_path)
        plans.append(NotePlan(
            n_path, pay, c_body, fields=flds,
            search_names=[comm.label], entity_type="arc",
        ))
        c_canvas = community_canvas(graph, comm, blueprint, e_paths)
        plans.append(_json_plan(c_path, c_canvas))
    m_path = blueprint.vault["macro_note"]
    m_notes = {cid: note for cid, (note, _) in c_paths.items()}
    m_pay = macro_payload(graph, blueprint, m_notes)
    m_flds = {"id": "macro", "type": "overview", "aliases": [],
              "tags": ["overview"], "sources_count": len(graph.sources)}
    m_body = render_macro_note(graph, blueprint, m_notes)
    plans.append(NotePlan(m_path, m_pay, m_body, fields=m_flds))
    mc_path = m_path.rsplit(".md", 1)[0] + ".canvas"
    plans.append(_json_plan(mc_path, macro_canvas(graph, blueprint, e_paths)))
    if is_encyclopedic_blueprint(blueprint):
        for r, p, b, f, fl in chronology_plans(graph, blueprint, e_paths):
            plans.append(NotePlan(r, p, b, fields=f, apply_autolink=fl))
        plans.append(NotePlan(*politics_overview_plan(graph, blueprint)))
        plans.append(NotePlan(*lexicon_glossary_plan(graph, blueprint, e_paths)))
    from .indexes import index_plans

    plans.extend(index_plans(blueprint, e_paths, graph, c_paths, m_path))
    return plans
