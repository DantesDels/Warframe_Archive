"""QGraphicsView with dot grid, wheel zoom, drag-pan, shortcuts and fast LOD."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsView

from .ego import set_fast_interaction

ZOOM_FACTOR = 1.18
CANVAS_BG = "#0b1120"
GRID_DOT_COLOR = "#1e293b"
GRID_STEP = 48


class GraphGraphicsView(QGraphicsView):
    """Zoomable dark canvas with subtle spatial dot grid and smooth LOD throttling."""

    background_clicked = Signal()
    zoom_changed = Signal(float)
    fit_requested = Signal()
    escape_pressed = Signal()
    viewport_resized = Signal()

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
        self.setOptimizationFlag(
            QGraphicsView.OptimizationFlag.DontAdjustForAntialiasing, True
        )
        anchor = QGraphicsView.ViewportAnchor.AnchorUnderMouse
        self.setTransformationAnchor(anchor)
        self.setResizeAnchor(anchor)
        self.setBackgroundBrush(QBrush(QColor(CANVAS_BG)))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._pan_origin: QPoint | None = None
        self._press_origin: QPoint | None = None
        self._restore_timer = QTimer(self)
        self._restore_timer.setSingleShot(True)
        self._restore_timer.timeout.connect(self._end_fast_interaction)

    def _begin_fast_interaction(self) -> None:
        self.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        set_fast_interaction(self.scene(), True)
        self._restore_timer.start(120)

    def _end_fast_interaction(self) -> None:
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        set_fast_interaction(self.scene(), False)
        self.viewport().update()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        """Draw dark slate background with a lightweight spatial dot grid."""
        painter.fillRect(rect, QColor(CANVAS_BG))
        scale = self.transform().m11()
        if scale < 0.25:
            return
        step = GRID_STEP if scale >= 0.55 else GRID_STEP * 2
        x0, y0 = int(rect.left()), int(rect.top())
        pts = [
            QPointF(x, y)
            for x in range(x0 - x0 % step, int(rect.right()) + step, step)
            for y in range(y0 - y0 % step, int(rect.bottom()) + step, step)
        ]
        if 0 < len(pts) <= 2200:
            painter.setPen(QPen(QColor(GRID_DOT_COLOR), 1.8 / max(scale, 0.4)))
            painter.drawPoints(pts)

    def zoom_by(self, factor: float) -> None:
        cur = self.transform().m11()
        if (factor > 1 and cur > 6.0) or (factor < 1 and cur < 0.1):
            return
        self._begin_fast_interaction()
        self.scale(factor, factor)
        self.zoom_changed.emit(self.transform().m11())

    def fit_scene_rect(self, rect: QRectF) -> None:
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.zoom_changed.emit(self.transform().m11())

    def wheelEvent(self, event: Any) -> None:
        self.zoom_by(ZOOM_FACTOR if event.angleDelta().y() > 0 else 1 / ZOOM_FACTOR)

    def keyPressEvent(self, event: Any) -> None:
        actions = {
            Qt.Key.Key_Plus: lambda: self.zoom_by(ZOOM_FACTOR),
            Qt.Key.Key_Equal: lambda: self.zoom_by(ZOOM_FACTOR),
            Qt.Key.Key_Minus: lambda: self.zoom_by(1 / ZOOM_FACTOR),
            Qt.Key.Key_0: self.fit_requested.emit,
            Qt.Key.Key_Escape: self.escape_pressed.emit,
        }
        fn = actions.get(event.key())
        fn() if fn else super().keyPressEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self.viewport_resized.emit()

    def mousePressEvent(self, event: Any) -> None:
        pt = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton and self.itemAt(pt) is None:
            self._pan_origin = self._press_origin = pt
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self._pan_origin is not None:
            self._begin_fast_interaction()
            cur = event.position().toPoint()
            d, self._pan_origin = cur - self._pan_origin, cur
            hb, vb = self.horizontalScrollBar(), self.verticalScrollBar()
            hb.setValue(hb.value() - d.x())
            vb.setValue(vb.value() - d.y())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        was_pan, origin = self._pan_origin is not None, self._press_origin
        self._pan_origin = self._press_origin = None
        self.unsetCursor()
        if was_pan and origin is not None:
            if (event.position().toPoint() - origin).manhattanLength() <= 4:
                self.background_clicked.emit()
            return
        super().mouseReleaseEvent(event)
