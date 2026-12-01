"""Sortable, filterable read-only table view with optional multi-selection."""

from __future__ import annotations

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QTableView

from .location_delegate import LocationDelegate
from .table_filter import SORT_ROLE, apply_column_sizing, configure_header, sort_key

MAX_VISIBLE_ROWS = 500


class SimpleTable(QTableView):
    """Ergonomic table with sorting, filtering, tooltips and multi-select."""

    def __init__(
        self, headers: list[str], equal_columns: bool = False,
        stretch_columns: list[int] | None = None, elide_first: bool = False,
        left_columns: set[int] | None = None, multi_select: bool = False,
        column_widths: dict[int, int] | None = None,
        hidden_columns: set[int] | None = None,
    ) -> None:
        super().__init__()
        self._equal_columns, self._stretch_columns = equal_columns, stretch_columns
        self._elide_first = elide_first
        self._column_widths = column_widths or {}
        self._hidden_columns = hidden_columns or set()
        self._all_ids: list[str] = []
        self.total_row_count = 0
        self.model_data = QStandardItemModel(0, len(headers))
        self.model_data.setHorizontalHeaderLabels(headers)
        ci = Qt.CaseSensitivity.CaseInsensitive
        self.proxy = QSortFilterProxyModel(
            self, filterCaseSensitivity=ci, sortCaseSensitivity=ci, filterKeyColumn=-1
        )
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        sel = QAbstractItemView.SelectionMode
        self.setSelectionMode(
            sel.ExtendedSelection if multi_select else sel.SingleSelection
        )
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(32)
        h = self.horizontalHeader()
        h.setVisible(True)
        h.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        h.setStretchLastSection(False)
        h.setMinimumSectionSize(64)
        h.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        h.sectionClicked.connect(self._ensure_sort_role)
        self.setSortingEnabled(True)
        if elide_first:
            self.setItemDelegateForColumn(0, LocationDelegate(self))
            self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.use_proxy(self.proxy)

    def use_proxy(self, proxy: QSortFilterProxyModel) -> None:
        proxy.setSourceModel(self.model_data)
        self.proxy = proxy
        self.setModel(proxy)
        configure_header(
            self.horizontalHeader(), self.model_data.columnCount(),
            equal_columns=self._equal_columns, stretch_columns=self._stretch_columns,
        )

    def _ensure_sort_role(self, column: int) -> None:
        for r in range(self.model_data.rowCount()):
            if (it := self.model_data.item(r, column)) and it.data(SORT_ROLE) is None:
                it.setData(sort_key(it.text()), SORT_ROLE)
        self.proxy.setSortRole(SORT_ROLE)

    def set_rows(self, rows: list[list[str]], ids: list[str] | None = None) -> None:
        self.total_row_count = len(rows)
        self._all_ids = [str(v) for v in ids] if ids else []
        capped = rows[:MAX_VISIBLE_ROWS]
        self.proxy.setSourceModel(None)
        self.model_data.blockSignals(True)
        self.model_data.removeRows(0, self.model_data.rowCount())
        al = Qt.AlignmentFlag
        left, center = al.AlignVCenter | al.AlignLeft, al.AlignCenter
        url_cols = {c for r in capped for c, v in enumerate(r) if "://" in str(v)}
        for idx, row in enumerate(capped):
            items = [QStandardItem(str(v)) for v in row]
            for col, it in enumerate(items):
                it.setTextAlignment(left if col in url_cols else center)
                if len(capped) <= 64 or idx == 0:
                    it.setToolTip(it.text())
            if ids and idx < len(ids) and items:
                items[0].setData(ids[idx], Qt.ItemDataRole.UserRole)
            self.model_data.appendRow(items)
        self.model_data.blockSignals(False)
        self.proxy.setSourceModel(self.model_data)
        apply_column_sizing(
            self, self.model_data.columnCount(), column_widths=self._column_widths,
            hidden_columns=self._hidden_columns, elide_first=self._elide_first,
        )

    def set_filter(self, query: str) -> int:
        self.proxy.setFilterFixedString(query.strip())
        return self.proxy.rowCount()

    def selected_ids(self) -> list[str]:
        idxs = self.selectionModel().selectedRows() if self.selectionModel() else []
        if idxs and len(self._all_ids) > MAX_VISIBLE_ROWS and (
            len(idxs) == self.proxy.rowCount() == self.model_data.rowCount()
        ):
            return list(self._all_ids)
        return [
            str(it.data(Qt.ItemDataRole.UserRole))
            for idx in idxs
            if (it := self.model_data.item(self.proxy.mapToSource(idx).row(), 0))
            and it.data(Qt.ItemDataRole.UserRole) is not None
        ]

    def selected_id(self) -> str | None:
        return next(iter(self.selected_ids()), None)
