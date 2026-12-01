"""Floating camera HUD, Ego-Graph focus pill and empty-state overlay for canvas."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

_HUD_CSS = (
    "QFrame#GraphCameraHud, QFrame#GraphFocusBanner {"
    " background: rgba(15, 23, 42, 224); border: 1px solid #334155;"
    " border-radius: 8px; }"
    "QFrame#GraphCameraHud QPushButton, QFrame#GraphFocusBanner QPushButton {"
    " background: #1e293b; color: #f1f5f9; border: 1px solid #475569;"
    " border-radius: 5px; padding: 3px 8px; font-size: 12px; font-weight: 600; }"
    "QFrame#GraphCameraHud QPushButton:hover,"
    " QFrame#GraphFocusBanner QPushButton:hover {"
    " background: #334155; border-color: #38bdf8; }"
    "QLabel#GraphHudText { color: #e2e8f0; font-size: 12px; font-weight: 600;"
    " padding: 0 4px; }"
    "QFrame#GraphEmptyState { background: rgba(15, 23, 42, 235);"
    " border: 1px solid #334155; border-radius: 10px; }"
    "QLabel#GraphEmptyTitle { color: #f8fafc; font-size: 15px; font-weight: 700; }"
    "QLabel#GraphEmptyDesc { color: #94a3b8; font-size: 12px; }"
    "QPushButton#GraphEmptyCta { background: #2563eb; color: #ffffff;"
    " border: 1px solid #3b82f6; border-radius: 6px; padding: 6px 14px;"
    " font-weight: 700; }"
    "QPushButton#GraphEmptyCta:hover { background: #1d4ed8; }"
)


def _hud_btn(
    text: str, on_click: Callable[[], None], tip: str = "", name: str = ""
) -> QPushButton:
    btn = QPushButton(text, objectName=name, toolTip=tip)
    btn.clicked.connect(on_click)
    return btn


class GraphCanvasOverlay:
    """Manage floating camera controls, focus pill and empty-state card on viewport."""

    def __init__(
        self, viewport: QWidget, *, on_zoom_in: Callable[[], None],
        on_zoom_out: Callable[[], None], on_fit: Callable[[], None],
        on_clear_focus: Callable[[], None], on_extract: Callable[[], None],
        can_extract: bool,
    ) -> None:
        self._viewport, self._can_extract = viewport, can_extract
        self.focus_banner = QFrame(viewport, objectName="GraphFocusBanner")
        self.focus_banner.setStyleSheet(_HUD_CSS)
        fb_lay = QHBoxLayout(self.focus_banner)
        fb_lay.setContentsMargins(10, 5, 8, 5)
        self.focus_label = QLabel("", objectName="GraphHudText")
        self.reset_focus_btn = _hud_btn(
            "✕ Vue globale", on_clear_focus, "Quitter Ego-Graph (Échap)",
            "GraphResetFocusButton",
        )
        for w in (self.focus_label, self.reset_focus_btn):
            fb_lay.addWidget(w)
        self.focus_banner.hide()

        self.camera_hud = QFrame(viewport, objectName="GraphCameraHud")
        self.camera_hud.setStyleSheet(_HUD_CSS)
        cam_lay = QHBoxLayout(self.camera_hud)
        cam_lay.setContentsMargins(6, 5, 6, 5)
        cam_lay.setSpacing(4)
        self.zoom_label = QLabel("100 %", objectName="GraphHudText")
        self.fit_btn = _hud_btn("Ajuster", on_fit, "Ajuster (0)", "GraphFitButton")
        for w in (
            _hud_btn("−", on_zoom_out, "Dézoomer (-)"), self.zoom_label,
            _hud_btn("+", on_zoom_in, "Zoomer (+)"), self.fit_btn,
        ):
            cam_lay.addWidget(w)

        self.empty_card = QFrame(viewport, objectName="GraphEmptyState")
        self.empty_card.setStyleSheet(_HUD_CSS)
        e_lay = QVBoxLayout(self.empty_card)
        e_lay.setContentsMargins(20, 16, 20, 16)
        center = Qt.AlignmentFlag.AlignCenter
        self.empty_title = QLabel("Aucun nœud à afficher", objectName="GraphEmptyTitle")
        self.empty_title.setAlignment(center)
        self.empty_desc = QLabel("", objectName="GraphEmptyDesc")
        self.empty_desc.setAlignment(center)
        self.empty_desc.setWordWrap(True)
        self.empty_cta = _hud_btn(
            "Extraire les connaissances", on_extract, name="GraphEmptyCta"
        )
        for w in (self.empty_title, self.empty_desc):
            e_lay.addWidget(w)
        e_lay.addWidget(self.empty_cta, alignment=center)
        self.empty_card.hide()
        self.reposition()

    def set_zoom_percent(self, scale: float) -> None:
        self.zoom_label.setText(f"{max(10, int(round(scale * 100)))} %")

    def set_focus(self, label: str | None, neighbor_count: int = 0) -> None:
        if not label:
            self.focus_banner.hide()
            return
        short = label if len(label) <= 28 else f"{label[:25]}..."
        self.focus_label.setText(f"Ego-Graph : {short} ({neighbor_count} voisins)")
        self.focus_banner.show()
        self.reposition()

    def set_empty_state(
        self, visible: bool, *, is_knowledge: bool = False, has_raw_nodes: bool = False
    ) -> None:
        if not visible:
            self.empty_card.hide()
            return
        no_kg = is_knowledge and not has_raw_nodes
        title = (
            "Aucun graphe de connaissances extrait"
            if no_kg else "Aucun nœud visible avec ces filtres"
        )
        desc = (
            "Extrayez les entités et relations pour explorer la carte du lore."
            if no_kg else "Activez davantage de catégories ou abaissez le degré min."
        )
        self.empty_title.setText(title)
        self.empty_desc.setText(desc)
        self.empty_cta.setVisible(no_kg and self._can_extract)
        self.empty_card.setFixedWidth(min(360, max(240, self._viewport.width() - 40)))
        self.empty_card.show()
        self.reposition()

    def reposition(self) -> None:
        w, h = self._viewport.width(), self._viewport.height()
        self.focus_banner.adjustSize()
        self.focus_banner.move(12, 12)
        self.camera_hud.adjustSize()
        self.camera_hud.move(12, max(12, h - self.camera_hud.height() - 12))
        if self.empty_card.isVisible():
            self.empty_card.adjustSize()
            ew, eh = self.empty_card.width(), self.empty_card.height()
            self.empty_card.move(max(12, (w - ew) // 2), max(12, (h - eh) // 2))
