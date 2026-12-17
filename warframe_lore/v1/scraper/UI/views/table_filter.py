"""Reusable table filter bar, sort keys and column-sizing helpers."""

from __future__ import annotations

import re
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableView,
)

SORT_ROLE = int(Qt.ItemDataRole.UserRole) + 2
_NUM_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*%?\s*$")


def sort_key(text: str) -> float | str:
    """Return a numeric sort value for numbers/percentages, else casefolded text."""
    stripped = text.strip()
    if stripped and (stripped[0].isdigit() or stripped[0] == "-"):
        match = _NUM_RE.match(stripped)
        if match:
            return float(match.group(1))
    return text.casefold()


def configure_table_view(
    table: QTableView, *, multi_select: bool, editable: bool
) -> None:
    """Apply standard selection, edit-trigger and header defaults to a table."""
    table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
    sel = QAbstractItemView.SelectionMode
    mode = sel.ExtendedSelection if multi_select else sel.SingleSelection
    table.setSelectionMode(mode)
    tr = QAbstractItemView.EditTrigger
    table.setEditTriggers(
        tr.DoubleClicked | tr.EditKeyPressed if editable else tr.NoEditTriggers
    )
    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    vh = table.verticalHeader()
    vh.setVisible(False)
    vh.setDefaultSectionSize(32)
    table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
    table.setSortingEnabled(True)


def configure_header(
    header: QHeaderView,
    count: int,
    *,
    equal_columns: bool,
    stretch_columns: list[int] | None,
) -> None:
    """Keep every column interactively resizable so user widths always stick."""
    _ = (count, stretch_columns)
    header.setVisible(True)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
    header.setMinimumSectionSize(64)
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(equal_columns)


def apply_column_sizing(
    table: QTableView,
    count: int,
    *,
    column_widths: dict[int, int],
    hidden_columns: set[int],
    elide_first: bool,
    saved_widths: dict[int, int] | None = None,
    stretch_columns: list[int] | None = None,
) -> None:
    """Apply saved user widths first, else explicit/default clamped widths."""
    saved = saved_widths or {}
    primary = set(stretch_columns) if stretch_columns else {0}
    model = table.model()
    row_count = model.rowCount() if model is not None else 0
    for col in range(count):
        if col in hidden_columns:
            table.setColumnHidden(col, True)
            continue
        if col in saved:
            table.setColumnWidth(col, saved[col])
        elif col in column_widths:
            table.setColumnWidth(col, column_widths[col])
        elif col in primary:
            table.setColumnWidth(col, 340)
        elif row_count <= 80:
            table.resizeColumnToContents(col)
            table.setColumnWidth(col, max(76, min(260, table.columnWidth(col) + 16)))
        else:
            table.setColumnWidth(col, 120)
    if elide_first:
        table.horizontalScrollBar().setValue(0)


def build_filter_bar(
    placeholder: str,
    total: int,
    on_filter: Callable[[str], int],
    *,
    unit: str = "éléments",
) -> tuple[QHBoxLayout, QLineEdit, QLabel]:
    """Create a filter QLineEdit with clear button and a live count label."""
    bar = QHBoxLayout()
    bar.setSpacing(8)
    search = QLineEdit()
    search.setObjectName("TableFilterInput")
    search.setClearButtonEnabled(True)
    search.setPlaceholderText(placeholder)
    count_label = QLabel(_count_text(total, total, unit))
    count_label.setObjectName("MutedHint")

    def _on_text(text: str) -> None:
        visible = on_filter(text)
        count_label.setText(_count_text(visible, total, unit))

    search.textChanged.connect(_on_text)
    bar.addWidget(search, 1)
    bar.addWidget(count_label)
    return bar, search, count_label


def _count_text(visible: int, total: int, unit: str) -> str:
    return f"{total} {unit}" if visible == total else f"{visible} / {total} {unit}"
