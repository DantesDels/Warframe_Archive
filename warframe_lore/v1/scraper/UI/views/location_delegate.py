"""Delegate rendering long source locations without losing the URL."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem


class LocationDelegate(QStyledItemDelegate):
    """Paint a location with middle elision, left-aligned for URLs and centered else."""

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """Render the elided text using URL left-alignment or center alignment."""
        if painter is None:
            return
        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor("#dbeafe"))
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        rect: QRect = option.rect.adjusted(8, 0, -8, 0)
        elided = option.fontMetrics.elidedText(
            text, Qt.TextElideMode.ElideMiddle, max(0, rect.width())
        )
        raw_align = index.data(Qt.ItemDataRole.TextAlignmentRole)
        is_left = "://" in text or (
            raw_align is not None
            and bool(Qt.AlignmentFlag(raw_align) & Qt.AlignmentFlag.AlignLeft)
        )
        align = (
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
            if is_left
            else Qt.AlignmentFlag.AlignCenter
        )
        painter.setPen(QColor("#1e293b"))
        painter.drawText(rect, align, elided)
        painter.restore()
