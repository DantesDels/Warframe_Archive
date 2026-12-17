"""Persistent per-table column width storage for all Qt table views."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from weakref import WeakSet

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QTableView

from ...storage import default_data_dir, read_json, write_json

_OVERRIDE_PATH: Path | None = None
_ACTIVE_BINDERS: WeakSet[ColumnWidthBinder] = WeakSet()
_DEBOUNCE_MS = 150


def set_column_widths_path(path: Path | None) -> None:
    """Set the JSON file backing persisted table column widths (None = default)."""
    global _OVERRIDE_PATH
    _OVERRIDE_PATH = Path(path) if path is not None else None


def get_column_widths_path() -> Path:
    """Return the active JSON path where table column widths are persisted."""
    return _OVERRIDE_PATH or (default_data_dir() / "table_columns.json")


def flush_all_column_widths() -> None:
    """Synchronously flush any pending debounced column-width writes."""
    for binder in list(_ACTIVE_BINDERS):
        binder.flush()


def _load_table_widths(path: Path, table_key: str) -> dict[int, int]:
    raw = read_json(path, {})
    tables = raw.get("tables") if isinstance(raw, dict) else None
    entry = tables.get(table_key) if isinstance(tables, dict) else None
    if not isinstance(entry, dict):
        return {}
    out: dict[int, int] = {}
    for col_s, width in entry.items():
        try:
            col_i, width_i = int(col_s), int(width)
        except (TypeError, ValueError):
            continue
        if col_i >= 0 and width_i >= 24:
            out[col_i] = width_i
    return out


def _save_table_widths(path: Path, table_key: str, widths: dict[int, int]) -> None:
    raw = read_json(path, {})
    data: dict[str, Any] = raw if isinstance(raw, dict) else {}
    tables_raw = data.get("tables")
    tables: dict[str, Any] = dict(tables_raw) if isinstance(tables_raw, dict) else {}
    tables[table_key] = {str(k): int(v) for k, v in sorted(widths.items())}
    data["tables"] = tables
    write_json(path, data)


class ColumnWidthBinder(QObject):
    """Persist and restore user-resized column widths for one ``QTableView``."""

    def __init__(
        self, table: QTableView, table_key: str, *, path: Path | None = None
    ) -> None:
        super().__init__(table)
        self._table, self._key = table, table_key
        self._path = Path(path) if path is not None else get_column_widths_path()
        self._widths = _load_table_widths(self._path, table_key)
        self._restoring, self._dirty = False, False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(_DEBOUNCE_MS)
        self._timer.timeout.connect(self.flush)
        table.horizontalHeader().sectionResized.connect(self._on_section_resized)
        _ACTIVE_BINDERS.add(self)

    def saved_widths(self) -> dict[int, int]:
        """Return a copy of the currently persisted column widths."""
        return dict(self._widths)

    @contextmanager
    def restoring(self) -> Iterator[None]:
        """Suppress save callbacks while applying programmatic column widths."""
        prev, self._restoring = self._restoring, True
        try:
            yield
        finally:
            self._restoring = prev

    def apply_saved(self, defaults: dict[int, int] | None = None) -> None:
        """Apply saved widths (falling back to ``defaults``) without saving."""
        merged = {**(defaults or {}), **self._widths}
        with self.restoring():
            for col, width in merged.items():
                if not self._table.isColumnHidden(col):
                    self._table.setColumnWidth(col, width)

    def _on_section_resized(self, column: int, _old: int, new_size: int) -> None:
        if self._restoring or new_size < 24 or self._table.isColumnHidden(column):
            return
        if self._widths.get(column) == new_size:
            return
        self._widths[column] = int(new_size)
        self._dirty = True
        self._timer.start()

    def flush(self) -> None:
        """Write pending width changes to disk immediately."""
        try:
            if self._timer.isActive():
                self._timer.stop()
        except RuntimeError:
            _ACTIVE_BINDERS.discard(self)
        if not self._dirty:
            return
        self._dirty = False
        _save_table_widths(self._path, self._key, self._widths)


def bind_table_column_widths(
    table: QTableView, table_key: str, *, path: Path | None = None
) -> ColumnWidthBinder:
    """Attach a persistent :class:`ColumnWidthBinder` to ``table``."""
    return ColumnWidthBinder(table, table_key, path=path)
