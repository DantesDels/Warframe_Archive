"""Data tab showing scraped/exported files with direct open, MD preview and reset."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QItemSelection, QModelIndex, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from .cleanup import clear_universe_data, export_dir_for
from .markdown_preview import MarkdownPreviewPane
from .tree import (
    add_dir,
    data_roots,
    index_file_path,
    open_local_file,
    readable_preview,
)


def data_view(
    workspace: Any,
    universe: dict[str, Any],
    on_change: Callable[[], None] | None = None,
) -> QWidget:
    """Build the Data tab for one universe with Markdown preview and file open."""
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(6, 6, 6, 6)
    layout.setSpacing(6)
    uid = str(universe["id"])
    roots = data_roots(workspace, uid)

    bar = QHBoxLayout()
    roots_label = QLabel("Dossiers : " + " | ".join(map(str, roots)))
    roots_label.setToolTip("\n".join(map(str, roots)))
    roots_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    roots_label.setMinimumWidth(0)
    open_file_btn = QPushButton("Ouvrir le fichier", objectName="DataOpenFileButton")
    open_file_btn.setToolTip("Ouvrir le fichier sélectionné avec l'application système")
    open_file_btn.setEnabled(False)
    open_btn = QPushButton("Ouvrir le dossier", objectName="DataOpenFolderButton")
    clear_btn = QPushButton("Vider les données", objectName="DangerButton")
    clear_btn.setToolTip(
        "Supprime les documents collectés, exécutions, exports et cache incrémental "
        "de cet Univers (conserve l'Univers et ses sources configurées)."
    )
    bar.addWidget(roots_label, 1)
    bar.addWidget(open_file_btn)
    bar.addWidget(open_btn)
    bar.addWidget(clear_btn)
    layout.addLayout(bar)

    splitter = QSplitter(Qt.Orientation.Horizontal)
    tree = QTreeView(headerHidden=True, alternatingRowColors=True)
    model = QStandardItemModel()
    tree.setModel(model)
    preview = MarkdownPreviewPane(toggle_name="DataMarkdownToggle")
    splitter.addWidget(tree)
    splitter.addWidget(preview)
    splitter.setStretchFactor(0, 1)
    splitter.setStretchFactor(1, 2)
    layout.addWidget(splitter, 1)

    def _reload() -> None:
        _populate(model, data_roots(workspace, uid))
        tree.expandAll()
        preview.set_content("")
        open_file_btn.setEnabled(False)

    def _open_folder() -> None:
        target = export_dir_for(workspace, uid)
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve())))

    def _open_file(index: QModelIndex | None = None) -> None:
        idx = index if index is not None else tree.currentIndex()
        open_local_file(index_file_path(idx))

    def _clear_data() -> None:
        name = str(universe.get("name") or uid)
        reply = QMessageBox.question(
            widget,
            "Vider les données",
            f"Réinitialiser toutes les données collectées pour « {name} » ?\n\n"
            "• Documents collectés, historique d'exécutions et versions supprimés\n"
            "• Fichiers exportés et cache incrémental réinitialisés\n"
            "• L'Univers et vos sources configurées sont conservés.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        clear_universe_data(workspace, uid)
        _reload()
        if on_change is not None:
            on_change()

    open_file_btn.clicked.connect(lambda: _open_file())
    open_btn.clicked.connect(_open_folder)
    clear_btn.clicked.connect(_clear_data)
    tree.doubleClicked.connect(_open_file)
    _reload()
    selection_model = tree.selectionModel()
    if selection_model is not None:
        def _on_sel(_s: QItemSelection, _d: QItemSelection) -> None:
            path = index_file_path(tree.currentIndex())
            open_file_btn.setEnabled(path is not None)
            if path is None:
                preview.set_content("")
            else:
                preview.set_content(
                    readable_preview(path), suffix=path.suffix, auto_markdown=True
                )

        selection_model.selectionChanged.connect(_on_sel)
    return widget


def _populate(model: QStandardItemModel, roots: list[Path]) -> None:
    model.clear()
    root_item = model.invisibleRootItem()
    if not any(path.exists() for path in roots):
        empty = QStandardItem("Aucune donnée exportée pour cet univers.")
        empty.setEditable(False)
        root_item.appendRow(empty)
        return
    for path in roots:
        if path.exists():
            add_dir(root_item, path)
