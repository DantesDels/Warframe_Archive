"""Action handlers for the sources tab with single-save batch mutations."""

from __future__ import annotations

from contextlib import nullcontext
from typing import Any, cast

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ..dialogs.add_source_dialog import AddSourceDialog
from ..manual_import import register_manual_source
from ..security import validate_import
from .candidates.language_selector import (
    confirm_and_cleanup_universe,
    universe_allowed_languages,
)


def _batch(workspace: Any) -> Any:
    return workspace.batch_save() if hasattr(workspace, "batch_save") else nullcontext()


def build_actions(view: Any) -> QVBoxLayout:
    box = QVBoxLayout(spacing=4)
    top, bottom = QHBoxLayout(spacing=6), QHBoxLayout(spacing=6)
    view._suspend_btn = QPushButton("Suspendre")
    view._suspend_btn.clicked.connect(lambda: toggle_suspend(view))
    top_specs = (
        ("+ Ajouter une source", "PrimaryButton", lambda: add_url(view)),
        ("+ Importer fichier", "", lambda: import_file(view)),
        ("+ Importer dossier", "", lambda: import_directory(view)),
        ("Nettoyer hors-langue", "", lambda: purge_sources_languages(view)),
    )
    for label, obj_name, slot in top_specs:
        btn = QPushButton(label, objectName=obj_name)
        btn.clicked.connect(slot)
        top.addWidget(btn)
    top.addStretch(1)
    bottom.addWidget(view._suspend_btn)
    for label, slot in (
        ("Modifier", lambda: edit_source(view)),
        ("Supprimer", lambda: delete_source(view)),
        ("Blacklister", lambda: blacklist_source(view)),
        ("Forcer MAJ", lambda: force_update(view)),
    ):
        btn = QPushButton(label)
        btn.clicked.connect(slot)
        bottom.addWidget(btn)
    bottom.addStretch(1)
    box.addLayout(top)
    box.addLayout(bottom)
    return box


def purge_sources_languages(view: Any) -> None:
    """Scan and remove off-language and off-topic entries for the universe."""
    uid = str(view.universe.get("id", ""))
    confirm_and_cleanup_universe(
        view, view.workspace, uid,
        universe_allowed_languages(view.workspace, uid), view.on_change,
    )


def add_url(view: Any) -> None:
    """Open the guided dialog to add a manual URL, file or folder source."""
    dialog = AddSourceDialog(view, mode="source")
    if dialog.exec() and dialog.result_payload is not None:
        p = dialog.result_payload
        _add_location(view, p["location"], p["kind"], p.get("categories") or None)


def import_file(view: Any) -> None:
    if path := QFileDialog.getOpenFileName(view, "Importer un fichier")[0]:
        _add_location(view, path, "document")


def import_directory(view: Any) -> None:
    """Add a local directory as a recursive structured-document source."""
    if path := QFileDialog.getExistingDirectory(view, "Importer un dossier"):
        _add_location(view, path, "local_directory")


def _add_location(
    view: Any, location: str, kind: str, categories: list[str] | None = None
) -> None:
    allowed, reason = validate_import(location)
    if not allowed:
        return QMessageBox.critical(view, "Sécurité à l'import", reason)  # type: ignore[return-value]
    _, created = register_manual_source(
        view.workspace, str(view.universe["id"]), location, kind, categories
    )
    if not created:
        return QMessageBox.information(view, "Source déjà présente", location)  # type: ignore[return-value]
    view.on_change()


def toggle_suspend(view: Any) -> None:
    if sources := cast(list[dict[str, Any]], view.selected_sources()):
        all_susp = all(str(s.get("status")) == "suspended" for s in sources)
        status = "approved" if all_susp else "suspended"
        _update_selected(view, sources, status=status, selected=status == "approved")


def edit_source(view: Any) -> None:
    if not (source := cast(dict[str, Any] | None, view.current_source())):
        return
    value, ok = QInputDialog.getText(
        view, "Modifier", "Emplacement :", text=str(source.get("location", ""))
    )
    if ok and value.strip():
        view.workspace.update_source(str(source["id"]), location=value.strip())
        view.on_change()


def delete_source(view: Any) -> None:
    if not (sources := cast(list[dict[str, Any]], view.selected_sources())):
        return
    n = len(sources)
    msg = f"Supprimer {n} sources ?" if n > 1 else "Supprimer la source ?"
    if QMessageBox.question(view, "Suppression", msg) == QMessageBox.StandardButton.Yes:
        with _batch(view.workspace):
            for src in sources:
                view.workspace.delete_source(str(src["id"]))
        view.on_change()


def blacklist_source(view: Any) -> None:
    if sources := cast(list[dict[str, Any]], view.selected_sources()):
        _update_selected(view, sources, status="blacklisted", selected=False)


def force_update(view: Any) -> None:
    if sources := cast(list[dict[str, Any]], view.selected_sources()):
        _update_selected(view, sources, forceUpdate=True)
        QMessageBox.information(view, "Forcer MAJ", "Mise à jour forcée demandée.")


def _update_selected(
    view: Any, sources: list[dict[str, Any]], **changes: Any
) -> None:
    with _batch(view.workspace):
        for src in sources:
            view.workspace.update_source(str(src["id"]), **changes)
    view.on_change()
