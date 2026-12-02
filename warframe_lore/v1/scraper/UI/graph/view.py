"""Graphify-inspired composite graph tab with floating HUD and rich inspector."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...graph.model import build_graph
from ...storage import workspace_data_dir
from .canvas_actions import (
    focus_node_by_id,
    handle_search_query,
    rebuild_canvas_scene,
)
from .ego import apply_scene_focus, node_neighbors
from .graphics_view import GraphGraphicsView
from .hud import GraphCanvasOverlay
from .semantic_worker import (
    SemanticExtractionController,
    load_saved_knowledge_graph,
)
from .sidebar import GraphSidebar
from .toolbar import (
    build_graph_toolbar,
    export_and_open_html,
    make_graph_splitter,
    show_fullscreen_graph,
)

_EMPTY_KG: dict[str, Any] = {
    "nodes": [],
    "edges": [],
    "meta": {"mode": "knowledge"},
}


class GraphCanvas(QWidget):
    """Full-height Graphify-style canvas with floating HUD, Top-N and Ego-Graph."""

    def __init__(
        self, graph: dict[str, Any], parent: QWidget | None = None, *,
        allow_popout: bool = True, export_dir: Path | None = None,
        knowledge_graph: dict[str, Any] | None = None,
        workspace: Any = None, universe: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(parent, minimumHeight=300)
        self._sources_graph, self._knowledge_graph = graph, knowledge_graph
        self._graph, self._export_dir = graph, export_dir
        self._node_items, self._selected_id, self._hovered_id = [], None, None
        can_extract, layout = bool(workspace and universe), QVBoxLayout(self, spacing=6)
        layout.setContentsMargins(4, 4, 4, 4)
        tb_res = build_graph_toolbar(
            allow_popout=allow_popout, can_extract=can_extract,
            on_mode_changed=self.set_mode, on_open_html=self.open_html_graph,
            on_extract=self.extract_knowledge, on_fullscreen=self.open_fullscreen,
            on_toggle_sidebar=lambda vis: self.sidebar.setVisible(vis),
        )
        toolbar, self.mode_combo, extract_btn, self._stats_badge = tb_res
        self._extractor = SemanticExtractionController(
            workspace, universe, export_dir, extract_btn,
            self._on_extract_done, self._on_extract_error,
        )
        layout.addWidget(toolbar)
        self.view = GraphGraphicsView(self)
        self.overlay = GraphCanvasOverlay(
            self.view.viewport(), on_zoom_in=lambda: self.view.zoom_by(1.25),
            on_zoom_out=lambda: self.view.zoom_by(0.8), on_fit=self.fit_graph,
            on_clear_focus=self.clear_focus, on_extract=self.extract_knowledge,
            can_extract=can_extract,
        )
        self.view.background_clicked.connect(self.clear_focus)
        self.view.escape_pressed.connect(self.clear_focus)
        self.view.fit_requested.connect(self.fit_graph)
        self.view.zoom_changed.connect(self.overlay.set_zoom_percent)
        self.view.viewport_resized.connect(self.overlay.reposition)
        self.sidebar = GraphSidebar(
            graph, on_filter=self._rebuild_scene, parent=self,
            on_search=lambda q: handle_search_query(self, q),
            on_select_node_id=lambda nid: focus_node_by_id(self, nid),
        )
        self.detail = self.sidebar.detail
        layout.addWidget(make_graph_splitter(self.view, self.sidebar), 1)
        self._rebuild_scene(self.sidebar.enabled_kinds())

    def set_mode(self, mode: str) -> None:
        idx = self.mode_combo.findData(mode)
        if idx >= 0 and self.mode_combo.currentIndex() != idx:
            return self.mode_combo.setCurrentIndex(idx)
        kg = self._knowledge_graph or _EMPTY_KG
        self._graph = kg if mode == "knowledge" else self._sources_graph
        self.clear_focus()
        self.sidebar.set_graph(self._graph)
        self._rebuild_scene(self.sidebar.enabled_kinds())

    def extract_knowledge(self) -> None:
        self._extractor.start()

    def _on_extract_done(self, graph: dict[str, Any], summary: str) -> None:
        self._knowledge_graph = graph
        self.set_mode("knowledge")
        self.sidebar.detail.setPlainText(f"Extraction terminée : {summary}")

    def _on_extract_error(self, msg: str) -> None:
        self.sidebar.detail.setPlainText(f"Erreur d'extraction : {msg}")

    def _sync_focus(self) -> None:
        s, h = self._selected_id, self._hovered_id
        apply_scene_focus(self.scene, self._node_items, selected_id=s, hovered_id=h)

    def _rebuild_scene(self, kinds: set[str]) -> None:
        rebuild_canvas_scene(self, kinds)

    def _on_node_hovered(self, node: dict[str, Any], entered: bool) -> None:
        self._hovered_id = str(node.get("id", "")) if entered else None
        self._sync_focus()

    def clear_focus(self) -> None:
        self._selected_id = self._hovered_id = None
        self.overlay.set_focus(None)
        self.sidebar.clear_inspector()
        self._sync_focus()

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self.fit_graph)

    def fit_graph(self) -> None:
        self.view.fit_scene_rect(self.scene.sceneRect())
        self.overlay.reposition()

    def show_node(self, node: dict[str, Any]) -> None:
        nid = str(node.get("id", ""))
        self._selected_id, nbs = nid or None, node_neighbors(self._graph, nid)
        self.overlay.set_focus(str(node.get("label") or nid), len(nbs))
        self._sync_focus()
        self.sidebar.show_node(node, nbs)

    def open_fullscreen(self) -> None:
        ex, kg = self._export_dir, self._knowledge_graph
        fn = lambda d: GraphCanvas(self._graph, d, allow_popout=False, export_dir=ex, knowledge_graph=kg)  # noqa: E731, E501
        show_fullscreen_graph(self, fn)

    def open_html_graph(self) -> Path:
        return export_and_open_html(self._graph, self._export_dir)


def graph_view(workspace: Any, universe: dict[str, Any]) -> QWidget:
    """Build the full-height Graph tab for one universe."""
    uid, ex = str(universe.get("id", "")), workspace_data_dir(workspace) / "exports"
    return GraphCanvas(
        build_graph(workspace, universe_id=uid), export_dir=ex / uid,
        knowledge_graph=load_saved_knowledge_graph(workspace, universe),
        workspace=workspace, universe=universe,
    )
