"""Scrollable Graphify-style inspector sidebar: search, density, kinds & neighbors."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QLabel, QScrollArea, QVBoxLayout, QWidget

from .items import NODE_COLORS, full_location, node_tooltip
from .sidebar_widgets import (
    SIDEBAR_CSS,
    build_density_card,
    build_inspector_card,
    build_search_card,
    make_card,
    make_chip_button,
    populate_node_list,
)

KIND_ORDER = (
    ("Universe", "Univers"),
    ("Source", "Sources"),
    ("Document", "Documents"),
    ("Candidate", "Candidats"),
)
SEMANTIC_KIND_ORDER = (
    ("Person", "Personnages"),
    ("Location", "Lieux"),
    ("Faction", "Factions"),
    ("Concept", "Concepts"),
    ("Timeline", "Chronologie"),
)
KIND_LABELS = dict(KIND_ORDER + SEMANTIC_KIND_ORDER)


class GraphSidebar(QWidget):
    """Scrollable inspector with live search list, Top-N presets and neighbors."""

    def __init__(
        self, graph: dict[str, Any], *, on_filter: Callable[[set[str]], None],
        on_search: Callable[[str], None],
        on_select_node_id: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_filter, self._current_url = on_filter, ""
        self._on_select = on_select_node_id or (lambda _nid: None)
        self.setMinimumWidth(240)
        self.setMaximumWidth(360)
        self.setStyleSheet(SIDEBAR_CSS)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        content = QWidget(objectName="ScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 2, 6, 6)
        s_card, self.search, self.search_results = build_search_card(
            on_search, self._on_select
        )
        d_card, self.max_nodes_spin, self.min_degree_spin = build_density_card(
            lambda: self._on_filter(self.enabled_kinds())
        )
        cat_card, self._cat_lay = make_card("Catégories", [
            make_chip_button("Tous", lambda: self._set_all_kinds(True)),
            make_chip_button("Aucun", lambda: self._set_all_kinds(False)),
        ])
        self.checks: dict[str, QCheckBox] = {}
        i_card, self.detail, self._url_btn, self._nb_title, self.neighbors_list = (
            build_inspector_card(self._open_url, self._on_select)
        )
        self.stats = QLabel(objectName="MutedHint")
        for w in (s_card, d_card, cat_card, i_card, self.stats):
            layout.addWidget(w)
        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self.set_graph(graph)

    def _set_all_kinds(self, checked: bool) -> None:
        for cb in self.checks.values():
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
        self._on_filter(self.enabled_kinds())

    def _open_url(self) -> None:
        if self._current_url.startswith(("http://", "https://")):
            QDesktopServices.openUrl(QUrl(self._current_url))

    def set_graph(self, graph: dict[str, Any]) -> None:
        while self._cat_lay.count() > 1:
            it = self._cat_lay.takeAt(1)
            if it and it.widget():
                it.widget().deleteLater()
        self.checks.clear()
        nodes, edges = graph.get("nodes", []), graph.get("edges", [])
        counts = dict(Counter(str(n.get("kind", "")) for n in nodes))
        mode = str((graph.get("meta") or {}).get("mode", ""))
        sem = mode == "knowledge" or any(k in counts for k, _ in SEMANTIC_KIND_ORDER)
        for kind, label in (SEMANTIC_KIND_ORDER if sem else KIND_ORDER):
            cb = QCheckBox(f"{label} ({counts.get(kind, 0)})")
            cb.setChecked(not (sem and kind == "Concept"))
            c = NODE_COLORS.get(kind, "#64748b")
            cb.setStyleSheet(
                f"QCheckBox{{color:#0f172a;font-weight:600;}}"
                f"QCheckBox::indicator:checked{{background:{c};border-color:{c};}}"
            )
            cb.toggled.connect(lambda _c: self._on_filter(self.enabled_kinds()))
            self._cat_lay.addWidget(cb)
            self.checks[kind] = cb
        self.clear_inspector()
        self.update_visible_stats(len(nodes), len(edges), len(nodes), len(edges))

    def clear_inspector(self) -> None:
        self._current_url = ""
        self._url_btn.hide()
        self.detail.setPlainText("Cliquez sur un nœud pour l'inspecter.")
        self._nb_title.setText("Voisins directs (0)")
        self.neighbors_list.clear()

    def set_search_matches(self, matches: list[dict[str, Any]]) -> None:
        populate_node_list(self.search_results, matches, KIND_LABELS, 20)
        self.search_results.setVisible(bool(matches))

    def max_nodes(self) -> int:
        return int(self.max_nodes_spin.value())

    def min_degree(self) -> int:
        return int(self.min_degree_spin.value())

    def update_visible_stats(self, sn: int, se: int, tn: int, te: int) -> None:
        self.stats.setText(f"Affichés : {sn}/{tn} nœuds · {se}/{te} liens")

    def enabled_kinds(self) -> set[str]:
        return {k for k, cb in self.checks.items() if cb.isChecked()}

    def show_node(
        self, node: dict[str, Any], neighbors: list[dict[str, Any]] | None = None
    ) -> None:
        self.detail.setPlainText(node_tooltip(node))
        loc = full_location(node)
        self._current_url = loc if loc.startswith(("http://", "https://")) else ""
        self._url_btn.setVisible(bool(self._current_url))
        nb = neighbors or []
        self._nb_title.setText(f"Voisins directs ({len(nb)})")
        populate_node_list(self.neighbors_list, nb, KIND_LABELS, 25)
