"""Compact styled header toolbar and fullscreen dialog helper for GraphCanvas."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ...graph.export import export_graph
from ..dialogs.responsive import fit_to_screen
from ..style import apply_theme

_TOOLBAR_CSS = (
    "QFrame#GraphToolbar { background: #f8fafc; border: 1px solid #cbd5e1;"
    " border-radius: 6px; }"
    "QLabel#GraphStatsBadge { background: #e2e8f0; color: #1e293b;"
    " border-radius: 10px; padding: 3px 9px; font-size: 12px; font-weight: 600; }"
    "QPushButton#GraphExtractButton { background: #eff6ff; color: #1d4ed8;"
    " border: 1px solid #93c5fd; font-weight: 600; }"
    "QPushButton#GraphExtractButton:hover { background: #dbeafe; }"
    "QPushButton#GraphToggleSidebarButton:checked { background: #e2e8f0;"
    " border-color: #64748b; font-weight: 600; }"
)


def build_graph_toolbar(
    *,
    allow_popout: bool,
    can_extract: bool,
    on_mode_changed: Callable[[str], None],
    on_open_html: Callable[[], Any],
    on_extract: Callable[[], None],
    on_fullscreen: Callable[[], None],
    on_toggle_sidebar: Callable[[bool], None],
) -> tuple[QFrame, QComboBox, QPushButton | None, QLabel]:
    """Create the GraphCanvas header bar with mode combo, stats pill and actions."""
    frame = QFrame(objectName="GraphToolbar")
    frame.setStyleSheet(_TOOLBAR_CSS)
    bar = QHBoxLayout(frame)
    bar.setContentsMargins(8, 5, 8, 5)
    bar.setSpacing(6)

    mode_combo = QComboBox(objectName="GraphModeCombo")
    mode_combo.setToolTip("Choisir la vue du graphe (Sources ou Connaissances)")
    mode_combo.addItem("Sources", "sources")
    mode_combo.addItem("Connaissances (GraphRAG)", "knowledge")
    mode_combo.currentIndexChanged.connect(
        lambda _i: on_mode_changed(str(mode_combo.currentData() or "sources"))
    )
    bar.addWidget(mode_combo)

    stats_badge = QLabel("0 nœuds · 0 liens", objectName="GraphStatsBadge")
    bar.addWidget(stats_badge)
    bar.addStretch(1)

    extract_btn: QPushButton | None = None
    if can_extract:
        extract_btn = QPushButton("Extraire", objectName="GraphExtractButton")
        extract_btn.setToolTip("Extraire les entités et relations (GraphRAG)")
        extract_btn.clicked.connect(on_extract)
        bar.addWidget(extract_btn)

    html_btn = QPushButton("Ouvrir HTML", objectName="GraphOpenHtmlButton")
    html_btn.setToolTip("Exporter et ouvrir le graphe interactif dans le navigateur")
    html_btn.clicked.connect(on_open_html)
    bar.addWidget(html_btn)

    if allow_popout:
        fs_btn = QPushButton("Plein écran", objectName="GraphFullscreenButton")
        fs_btn.setToolTip("Ouvrir le graphe en fenêtre plein écran")
        fs_btn.clicked.connect(on_fullscreen)
        bar.addWidget(fs_btn)

    toggle_btn = QPushButton("Panneau", objectName="GraphToggleSidebarButton")
    toggle_btn.setCheckable(True)
    toggle_btn.setChecked(True)
    toggle_btn.setToolTip("Afficher ou masquer le panneau d'inspection")
    toggle_btn.toggled.connect(on_toggle_sidebar)
    bar.addWidget(toggle_btn)

    return frame, mode_combo, extract_btn, stats_badge


def show_fullscreen_graph(
    parent: QWidget, canvas_factory: Callable[[QDialog], QWidget]
) -> None:
    """Display a GraphCanvas inside a full-size themed modal dialog."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Atelier v1 — Graphe (Plein écran)")
    apply_theme(dialog)
    lay = QVBoxLayout(dialog)
    lay.setContentsMargins(6, 6, 6, 6)
    lay.addWidget(canvas_factory(dialog), 1)
    fit_to_screen(
        dialog, ideal_width=1440, ideal_height=860, width_ratio=0.94, height_ratio=0.9
    )
    dialog.exec()


def export_and_open_html(graph: dict[str, Any], export_dir: Path | None) -> Path:
    """Export graph JSON + HTML and launch it in the system browser."""
    out_dir = export_dir or (Path(tempfile.gettempdir()) / "atelier_v1_graph")
    html_path = export_graph(out_dir, graph)[1]
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(html_path.resolve())))
    return html_path


def make_graph_splitter(left: QWidget, right: QWidget) -> QSplitter:
    """Build the 4:1 horizontal splitter holding the canvas view and sidebar."""
    splitter = QSplitter(Qt.Orientation.Horizontal)
    splitter.setHandleWidth(4)
    splitter.addWidget(left)
    splitter.addWidget(right)
    splitter.setStretchFactor(0, 4)
    splitter.setStretchFactor(1, 1)
    splitter.setCollapsible(0, False)
    splitter.setCollapsible(1, True)
    return splitter
