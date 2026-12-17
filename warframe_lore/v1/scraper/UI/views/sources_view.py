"""Sources tab with action bar, live filter, sorting and styled table."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..state.column_widths import bind_table_column_widths
from .delegates import SourceDelegate
from .source_model import SourceTableModel
from .sources_actions import build_actions
from .table_filter import build_filter_bar


class SourcesView(QWidget):
    """Interactive source management for one Universe."""

    def __init__(
        self, workspace: Any, universe: dict[str, Any], on_change: Callable[[], None]
    ) -> None:
        super().__init__()
        self.workspace = workspace
        self.universe = universe
        self.on_change = on_change
        self._suspend_btn: Any = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        layout.addLayout(build_actions(self))
        self.model = SourceTableModel()
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setItemDelegate(SourceDelegate(self.table))
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(90)
        self._width_binder = bind_table_column_widths(self.table, "sources_table")
        self._width_binder.apply_saved({0: 360, 1: 110, 2: 120, 3: 145})
        selection_model = self.table.selectionModel()
        if selection_model is not None:
            selection_model.selectionChanged.connect(lambda *_a: self.sync_actions())
        sources = cast(
            list[dict[str, Any]], self.workspace.sources_for(str(self.universe["id"]))
        )
        bar, self.filter_input, self.count_label = build_filter_bar(
            "Filtrer les sources par URL, type ou statut...",
            len(sources),
            self._apply_filter,
            unit="sources",
        )
        layout.addLayout(bar)
        layout.addWidget(self.table, 1)
        self.refresh()

    def _apply_filter(self, query: str) -> int:
        self.proxy.setFilterFixedString(query.strip())
        return self.proxy.rowCount()

    def refresh(self) -> None:
        sources = cast(
            list[dict[str, Any]], self.workspace.sources_for(str(self.universe["id"]))
        )
        self.model.set_sources(sources)
        self.count_label.setText(f"{self.proxy.rowCount()} sources")
        self.sync_actions()

    def selected_ids(self) -> list[str]:
        selection_model = self.table.selectionModel()
        if selection_model is None:
            return []
        ids: list[str] = []
        for idx in selection_model.selectedRows():
            src_row = self.proxy.mapToSource(idx).row()
            sid = self.model.source_id_at(src_row)
            if sid:
                ids.append(sid)
        return ids

    def selected_id(self) -> str | None:
        ids = self.selected_ids()
        return ids[0] if ids else None

    def selected_sources(self) -> list[dict[str, Any]]:
        ids = set(self.selected_ids())
        sources = cast(list[dict[str, Any]], self.workspace.data.get("sources", []))
        return [s for s in sources if str(s.get("id")) in ids]

    def current_source(self) -> dict[str, Any] | None:
        source_id = self.selected_id()
        sources = cast(list[dict[str, Any]], self.workspace.data.get("sources", []))
        return next((s for s in sources if str(s.get("id")) == source_id), None)

    def sync_actions(self) -> None:
        if self._suspend_btn is None:
            return
        sources = self.selected_sources()
        if sources and all(str(s.get("status")) == "suspended" for s in sources):
            self._suspend_btn.setText("Activer")
        else:
            self._suspend_btn.setText("Suspendre")
