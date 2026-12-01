"""Styled helper builders for the scrollable GraphSidebar cards."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

SIDEBAR_CSS = (
    "QFrame#GraphCard { background: #ffffff; border: 1px solid #cbd5e1;"
    " border-radius: 7px; }"
    "QLabel#GraphCardTitle { color: #334155; font-size: 11px; font-weight: 700;"
    " text-transform: uppercase; }"
    "QPushButton#GraphChipBtn { background: #f1f5f9; color: #334155;"
    " border: 1px solid #cbd5e1; border-radius: 10px; padding: 2px 8px;"
    " font-size: 11px; font-weight: 600; }"
    "QPushButton#GraphChipBtn:hover { background: #dbeafe; color: #1d4ed8;"
    " border-color: #93c5fd; }"
    "QPlainTextEdit#GraphNodeDetail { background: #f8fafc; color: #0f172a;"
    " border: 1px solid #e2e8f0; border-radius: 5px; font-size: 12px;"
    " font-family: 'Segoe UI', system-ui, sans-serif; padding: 6px; }"
    "QListWidget#GraphSearchResults, QListWidget#GraphNeighborsList {"
    " background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 5px;"
    " font-size: 12px; color: #0f172a; }"
    "QListWidget#GraphSearchResults::item, QListWidget#GraphNeighborsList::item {"
    " padding: 3px 6px; border-radius: 3px; }"
    "QListWidget#GraphSearchResults::item:hover,"
    " QListWidget#GraphNeighborsList::item:hover { background: #dbeafe; }"
)


def make_card(
    title: str, header_actions: list[QPushButton] | None = None
) -> tuple[QFrame, QVBoxLayout]:
    """Create a sleek bordered card with uppercase section title and optional chips."""
    card = QFrame(objectName="GraphCard")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(9, 7, 9, 8)
    lay.setSpacing(5)
    head = QHBoxLayout()
    head.setContentsMargins(0, 0, 0, 0)
    head.addWidget(QLabel(title, objectName="GraphCardTitle"))
    head.addStretch(1)
    for btn in header_actions or ():
        head.addWidget(btn)
    lay.addLayout(head)
    return card, lay


def make_chip_button(
    text: str, on_click: Callable[[], None], tip: str = ""
) -> QPushButton:
    """Create a compact pill-shaped helper button."""
    btn = QPushButton(text, objectName="GraphChipBtn", toolTip=tip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.clicked.connect(on_click)
    return btn


def build_search_card(
    on_search: Callable[[str], None], on_select: Callable[[str], None]
) -> tuple[QFrame, QLineEdit, QListWidget]:
    """Build the search input and collapsible clickable match list card."""
    card, lay = make_card("Recherche")
    search = QLineEdit(objectName="GraphSearchInput", clearButtonEnabled=True)
    search.setPlaceholderText("Rechercher un nœud...")
    search.textChanged.connect(on_search)
    results = QListWidget(objectName="GraphSearchResults")
    results.setMaximumHeight(115)
    results.hide()
    results.itemClicked.connect(
        lambda it: on_select(str(it.data(Qt.ItemDataRole.UserRole) or ""))
    )
    lay.addWidget(search)
    lay.addWidget(results)
    return card, search, results


def build_density_card(
    on_changed: Callable[[], None],
) -> tuple[QFrame, QSpinBox, QSpinBox]:
    """Build the Top-N / min-degree filter card with one-click density presets."""
    card, lay = make_card("Densité (Top-N)")
    row = QHBoxLayout()
    max_spin = QSpinBox(objectName="GraphMaxNodesSpin")
    max_spin.setRange(20, 1000)
    max_spin.setSingleStep(25)
    max_spin.setValue(200)
    deg_spin = QSpinBox(objectName="GraphMinDegreeSpin")
    deg_spin.setRange(0, 20)
    deg_spin.setValue(3)
    for lbl, sp in (("Max :", max_spin), ("Degré ≥", deg_spin)):
        sp.valueChanged.connect(lambda _v: on_changed())
        col = QHBoxLayout()
        col.addWidget(QLabel(lbl))
        col.addWidget(sp, 1)
        row.addLayout(col, 1)
    lay.addLayout(row)

    def _apply(max_n: int, min_d: int) -> None:
        for sp, val in ((max_spin, max_n), (deg_spin, min_d)):
            sp.blockSignals(True)
            sp.setValue(val)
            sp.blockSignals(False)
        on_changed()

    chips = QHBoxLayout()
    for label, mv, dv in (("Léger", 100, 4), ("Standard", 200, 3), ("Large", 500, 1)):
        chips.addWidget(make_chip_button(label, lambda m=mv, d=dv: _apply(m, d)))
    chips.addStretch(1)
    lay.addLayout(chips)
    return card, max_spin, deg_spin


def build_inspector_card(
    on_open_url: Callable[[], None], on_neighbor_clicked: Callable[[str], None]
) -> tuple[QFrame, QPlainTextEdit, QPushButton, QLabel, QListWidget]:
    """Build the light-themed node inspector with URL opener and neighbor list."""
    open_url_btn = make_chip_button("Ouvrir URL", on_open_url, "Ouvrir l'URL du nœud")
    open_url_btn.hide()
    card, lay = make_card("Inspecteur du nœud", [open_url_btn])
    detail = QPlainTextEdit(objectName="GraphNodeDetail", readOnly=True)
    detail.setMinimumHeight(92)
    detail.setMaximumHeight(160)
    nb_title = QLabel("Voisins directs (0)", objectName="GraphCardTitle")
    nb_list = QListWidget(objectName="GraphNeighborsList")
    nb_list.setMinimumHeight(70)
    nb_list.setMaximumHeight(145)
    nb_list.itemClicked.connect(
        lambda it: on_neighbor_clicked(str(it.data(Qt.ItemDataRole.UserRole) or ""))
    )
    for w in (detail, nb_title, nb_list):
        lay.addWidget(w)
    return card, detail, open_url_btn, nb_title, nb_list


def populate_node_list(
    widget: QListWidget, nodes: list[dict[str, Any]], labels: dict[str, str], limit: int
) -> None:
    """Fill a QListWidget with kind-prefixed node labels storing node IDs."""
    widget.clear()
    for node in nodes[:limit]:
        k_lbl = labels.get(str(node.get("kind", "")), "")
        txt = str(node.get("label") or node.get("id") or "")
        item = QListWidgetItem(f"[{k_lbl}] {txt}" if k_lbl else txt)
        item.setData(Qt.ItemDataRole.UserRole, str(node.get("id", "")))
        widget.addItem(item)
