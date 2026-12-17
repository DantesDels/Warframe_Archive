"""Bulk and single-item curation actions triggered from the candidates table."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem
from PySide6.QtWidgets import QMessageBox

from ...dialogs.add_source_dialog import AddSourceDialog
from ...manual_import import register_manual_candidate
from ..simple_table import SimpleTable
from ..table_filter import SORT_ROLE, sort_key
from .bulk import apply_bulk_status, batch_context, drop_sources
from .preview_worker import start_preview


def apply_status(
    table: SimpleTable, workspace: Any, on_change: Callable[[], None], status: str
) -> None:
    """Apply a lifecycle status to all selected candidates in one batch."""
    candidate_ids = table.selected_ids()
    if not candidate_ids:
        return
    apply_bulk_status(workspace, candidate_ids, status)
    on_change()


def remove_candidate(
    table: SimpleTable,
    workspace: Any,
    _universe: dict[str, Any],
    on_change: Callable[[], None],
) -> None:
    """Remove all selected candidates and their derived sources in one save."""
    candidate_ids = set(table.selected_ids())
    if not candidate_ids:
        return
    with batch_context(workspace):
        workspace.data["candidates"] = [
            c for c in cast(list[dict[str, Any]], workspace.data.get("candidates", []))
            if str(c.get("id", "")) not in candidate_ids
        ]
        drop_sources(workspace, {f"src-{cid}" for cid in candidate_ids})
        if hasattr(workspace, "save"):
            workspace.save()
    on_change()


def preview_children(
    table: SimpleTable,
    workspace: Any,
    universe: dict[str, Any],
    on_change: Callable[[], None],
) -> None:
    """Discover child URLs for every selected candidate in one batch."""
    selected_ids = table.selected_ids()
    if not selected_ids:
        return
    by_id = {
        str(item.get("id", "")): item
        for item in cast(
            list[dict[str, Any]], workspace.candidates_for(str(universe["id"]))
        )
    }
    locations = list(dict.fromkeys(
        loc for cid in selected_ids
        if (cand := by_id.get(cid)) and (loc := str(cand.get("location", "")).strip())
    ))
    if locations:
        start_preview(table, workspace, universe, locations, on_change)


def add_manual(
    table: SimpleTable,
    workspace: Any,
    universe: dict[str, Any],
    on_change: Callable[[], None],
) -> None:
    """Open the guided dialog to add a manual candidate (and optionally activate it)."""
    dialog = AddSourceDialog(table, mode="candidate")
    if not dialog.exec() or dialog.result_payload is None:
        return
    payload = dialog.result_payload
    _, created = register_manual_candidate(
        workspace,
        str(universe["id"]),
        payload["location"],
        payload["kind"],
        categories=payload.get("categories") or None,
        promote=bool(payload.get("promote")),
    )
    if not created:
        QMessageBox.information(
            table,
            "Candidat déjà présent",
            f"Cet emplacement figure déjà dans les candidats :\n{payload['location']}",
        )
        return
    on_change()


def commit_candidate_title(
    table: SimpleTable,
    workspace: Any,
    by_id: dict[str, dict[str, Any]],
    item: QStandardItem,
) -> None:
    """Persist an inline edit of the candidate Title column (column 1)."""
    if item.column() != 1:
        return
    first = table.model_data.item(item.row(), 0)
    cid = str(first.data(Qt.ItemDataRole.UserRole) or "") if first else ""
    cand = by_id.get(cid)
    if cand is None:
        return
    new_title = item.text().strip()
    if str(cand.get("title", "")) == new_title:
        return
    cand["title"] = new_title
    table.model_data.blockSignals(True)
    item.setText(new_title)
    item.setToolTip(new_title)
    item.setData(sort_key(new_title), SORT_ROLE)
    table.model_data.blockSignals(False)
    if hasattr(workspace, "save"):
        workspace.save()
