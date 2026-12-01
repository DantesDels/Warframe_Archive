"""Item delegates for styled centered source table cells."""

from __future__ import annotations

from typing import Any, cast

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QStyle,
    QStyledItemDelegate,
    QStyleOptionProgressBar,
    QStyleOptionViewItem,
)

from ..formatting import coerce_score, display_kind, display_source_status

STATUS_COLORS = {
    "approved": "#22a06b",
    "active": "#22a06b",
    "suspended": "#e06a5d",
}


class SourceDelegate(QStyledItemDelegate):
    """Render centered location, type, status badges and relevance bars."""

    def paint(
        self, painter: QPainter | None, option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        if painter is None:
            return
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor("#dbeafe"))
        col = index.column()
        raw = index.data(int(Qt.ItemDataRole.UserRole))
        src: dict[str, Any] = cast(dict[str, Any], raw) if isinstance(raw, dict) else {}
        if col == 0:
            ra, af = index.data(Qt.ItemDataRole.TextAlignmentRole), Qt.AlignmentFlag
            is_l = "://" in str(src.get("location", "")) or (
                ra is not None and bool(af(ra) & af.AlignLeft)
            )
            self._paint_location(painter, option, src, left_aligned=is_l)
        elif col == 1:
            painter.save()
            painter.setPen(QColor("#1e293b"))
            kind = display_kind(str(src.get("kind", "")))
            painter.drawText(option.rect, Qt.AlignmentFlag.AlignCenter, kind)
            painter.restore()
        elif col == 2:
            self._paint_badge(painter, option, str(src.get("status", "")))
        elif col == 3:
            self._paint_score(painter, option, coerce_score(src.get("score", 0)))
        else:
            super().paint(painter, option, index)

    def _paint_location(
        self, painter: QPainter, option: QStyleOptionViewItem,
        source: dict[str, Any], *, left_aligned: bool = False,
    ) -> None:
        painter.save()
        r = option.rect
        dot = "#e06a5d" if str(source.get("status", "")) == "suspended" else "#22a06b"
        elided = option.fontMetrics.elidedText(
            str(source.get("location", "")), Qt.TextElideMode.ElideMiddle,
            max(0, r.width() - 28),
        )
        tw = option.fontMetrics.horizontalAdvance(elided)
        x0 = r.left() + (8 if left_aligned else max(6, (r.width() - (14 + tw)) // 2))
        painter.setBrush(QColor(dot))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(x0, r.center().y() - 4, 8, 8)
        painter.setPen(QColor("#1e293b"))
        text_rect = (
            r.adjusted(22, 0, -6, 0) if left_aligned
            else QRect(x0 + 14, r.top(), tw + 4, r.height())
        )
        al = Qt.AlignmentFlag
        flags = (al.AlignVCenter | al.AlignLeft) if left_aligned else al.AlignCenter
        painter.drawText(text_rect, flags, elided)
        painter.restore()

    def _paint_badge(
        self, painter: QPainter, option: QStyleOptionViewItem, status: str
    ) -> None:
        label = display_source_status(status)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect.adjusted(8, 8, -8, -8)
        badge_w = min(100, max(64, option.fontMetrics.horizontalAdvance(label) + 20))
        rect.setWidth(badge_w)
        rect.moveLeft(option.rect.left() + (option.rect.width() - badge_w) // 2)
        painter.setBrush(QColor(STATUS_COLORS.get(status, "#64748b")))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 8, 8)
        painter.setPen(QPen(Qt.GlobalColor.white))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    def _paint_score(
        self, painter: QPainter, option: QStyleOptionViewItem, score: float
    ) -> None:
        r = option.rect
        pct = int(round(max(0.0, min(1.0, score)) * 100))
        bw, pw = min(76, max(24, r.width() - 56)), 38
        x0 = r.left() + max(4, (r.width() - (bw + 6 + pw)) // 2)
        bar = QStyleOptionProgressBar()
        bar.rect = QRect(x0, r.top() + 10, bw, max(6, r.height() - 20))
        bar.minimum, bar.maximum, bar.progress, bar.textVisible = 0, 100, pct, False
        painter.save()
        if option.widget is not None and option.widget.style() is not None:
            option.widget.style().drawControl(
                QStyle.ControlElement.CE_ProgressBar, bar, painter, option.widget
            )
        painter.fillRect(bar.rect.adjusted(1, 1, -1, -1), QColor("#e2e8f0"))
        fill = QRect(bar.rect)
        fill.setWidth(max(0, int(bar.rect.width() * pct / 100) - 2))
        painter.fillRect(
            fill.adjusted(1, 1, 0, -1), QColor("#22a06b" if pct >= 80 else "#94a3b8")
        )
        painter.setPen(QColor("#334155"))
        painter.drawText(
            QRect(x0 + bw + 6, r.top(), pw, r.height()),
            Qt.AlignmentFlag.AlignCenter,
            f"{pct} %",
        )
        painter.restore()
