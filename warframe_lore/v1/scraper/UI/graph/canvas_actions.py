"""Interaction controllers for GraphCanvas scene rebuild, search and focus."""

from __future__ import annotations

from typing import Any

from .ego import search_graph_nodes
from .scene import build_scene, filter_graph


def rebuild_canvas_scene(canvas: Any, kinds: set[str]) -> None:
    """Filter graph, rebuild QGraphicsScene, bind item signals and update HUD."""
    sub = filter_graph(
        canvas._graph,
        kinds,
        max_nodes=canvas.sidebar.max_nodes(),
        min_degree=canvas.sidebar.min_degree(),
        focus_id=canvas._selected_id,
    )
    canvas.scene, canvas._node_items = build_scene(sub)
    canvas.scene.setParent(canvas)
    canvas.view.setScene(canvas.scene)
    for item in canvas._node_items:
        item.node_clicked.connect(canvas.show_node)
        item.node_hovered.connect(canvas._on_node_hovered)
    s_n, s_e = len(sub.get("nodes", [])), len(sub.get("edges", []))
    t_n, t_e = len(canvas._graph.get("nodes", [])), len(canvas._graph.get("edges", []))
    canvas.sidebar.update_visible_stats(s_n, s_e, t_n, t_e)
    canvas._stats_badge.setText(f"{s_n}/{t_n} nœuds · {s_e} liens")
    is_kg = str((canvas._graph.get("meta") or {}).get("mode", "")) == "knowledge"
    canvas.overlay.set_empty_state(
        s_n == 0, is_knowledge=is_kg, has_raw_nodes=t_n > 0
    )
    canvas._sync_focus()
    canvas.fit_graph()


def handle_search_query(canvas: Any, query: str) -> None:
    """Update live search results list and focus the top matching node."""
    if not query.strip():
        canvas.sidebar.set_search_matches([])
        canvas.clear_focus()
        return
    matches = search_graph_nodes(canvas._graph, query)
    canvas.sidebar.set_search_matches(matches)
    if matches:
        focus_node_by_id(canvas, str(matches[0].get("id", "")))


def focus_node_by_id(canvas: Any, node_id: str) -> None:
    """Bring ``node_id`` into view, enabling its category if needed."""
    if not node_id:
        return
    for item in canvas._node_items:
        if str(item.node.get("id", "")) == node_id:
            canvas.view.centerOn(item)
            canvas.show_node(item.node)
            return
    node = next(
        (n for n in canvas._graph.get("nodes", []) if str(n.get("id")) == node_id),
        None,
    )
    if node is None:
        return
    cb = canvas.sidebar.checks.get(str(node.get("kind", "")))
    if cb is not None and not cb.isChecked():
        cb.blockSignals(True)
        cb.setChecked(True)
        cb.blockSignals(False)
    canvas._selected_id = node_id
    rebuild_canvas_scene(canvas, canvas.sidebar.enabled_kinds())
    canvas.show_node(node)
