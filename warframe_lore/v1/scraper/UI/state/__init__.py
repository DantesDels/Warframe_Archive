"""Persistent desktop UI state helpers (column widths, layout preferences)."""

from __future__ import annotations

from .column_widths import (
    ColumnWidthBinder,
    bind_table_column_widths,
    flush_all_column_widths,
    get_column_widths_path,
    set_column_widths_path,
)

__all__ = [
    "ColumnWidthBinder",
    "bind_table_column_widths",
    "flush_all_column_widths",
    "get_column_widths_path",
    "set_column_widths_path",
]
