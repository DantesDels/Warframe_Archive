"""Index note planning: root MOC and per-folder _Index.md files."""

from __future__ import annotations

from ..blueprint import Blueprint
from ..graph_engine.graph import KnowledgeGraph
from .domains import is_encyclopedic_blueprint
from .planning import NotePlan


def index_plans(
    blueprint: Blueprint,
    entity_paths: dict[str, str],
    graph: KnowledgeGraph,
    community_paths: dict[int, tuple[str, str]],
    macro_path: str,
) -> list[NotePlan]:
    """Plan the root MOC and one _Index.md per populated (or required) folder."""
    plans: list[NotePlan] = []
    folders: dict[str, list[tuple[str, str]]] = {}
    if is_encyclopedic_blueprint(blueprint):
        for spec in blueprint.entity_types.values():
            folders.setdefault(spec.folder, [])
    for entity_id, path in entity_paths.items():
        folder = path.rsplit("/", 1)[0]
        folders.setdefault(folder, []).append((graph.entities[entity_id].name, path))
    if is_encyclopedic_blueprint(blueprint) and graph.analysis:
        labels = {c.id: c.label for c in graph.analysis.communities}
        arcs_folder = blueprint.vault["arcs_folder"]
        folders.setdefault(arcs_folder, []).append(("Histoire globale", macro_path))
        for cid, (note, _c) in sorted(community_paths.items()):
            folders[arcs_folder].append((labels[cid], note))
        pol_folder = blueprint.vault.get("politics_folder", "05_Systeme_Politique")
        pol_note = f"{pol_folder}/00_Situation_Politique.md"
        folders.setdefault(pol_folder, []).insert(
            0, ("Situation politique et évolution", pol_note)
        )
    skip_custom_idx = (
        {
            blueprint.vault.get("chronology_folder", "01_Chronologie"),
            blueprint.vault.get("lexicon_folder", "07_Lexique"),
        }
        if is_encyclopedic_blueprint(blueprint)
        else set()
    )
    for folder, entries in sorted(folders.items()):
        if folder in skip_custom_idx:
            continue
        entries.sort()
        items = "\n".join(f"- [[{path}|{name}]]" for name, path in entries)
        body = f"# {folder}\n\n" + (items or "- *(Aucune entrée extraite.)*") + "\n"
        plans.append(NotePlan(
            f"{folder}/_Index.md", {"entries": entries}, body,
            fields={"id": f"index-{folder}", "type": "index", "aliases": [],
                    "tags": ["index"], "sources_count": 0},
            apply_autolink=False,
        ))
    links = [f"- [[{macro_path}|Vue globale]]"]
    links += [f"- [[{folder}/_Index.md|{folder}]]" for folder in sorted(folders)]
    if graph.analysis and not is_encyclopedic_blueprint(blueprint):
        labels = {c.id: c.label for c in graph.analysis.communities}
        links += [
            f"- [[{note}|{labels[cid]}]]"
            for cid, (note, _canvas) in sorted(community_paths.items())
        ]
    root = blueprint.vault["root_index"]
    plans.append(NotePlan(
        root, {"links": links}, "# Index\n\n" + "\n".join(links) + "\n",
        fields={"id": "root-index", "type": "index", "aliases": [],
                "tags": ["index"], "sources_count": 0},
        apply_autolink=False,
    ))
    return plans
