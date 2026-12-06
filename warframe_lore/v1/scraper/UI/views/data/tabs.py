"""Data tab showing raw exports, AI synthesis trigger, MD preview and direct open."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QItemSelection, QModelIndex, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QStandardItemModel
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from .actions import AiSynthesisWorker, confirm_clear_universe, launch_ai_synthesis
from .ai_pipeline import AiSynthesisOutcome
from .cleanup import export_dir_for
from .markdown_preview import MarkdownPreviewPane
from .tree import (
    data_roots,
    index_file_path,
    open_local_file,
    populate_tree,
    readable_preview,
)


def data_view(
    workspace: Any,
    universe: dict[str, Any],
    on_change: Callable[[], None] | None = None,
) -> QWidget:
    """Build the Data tab with raw export browser, AI synthesis and MD preview."""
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
    ai_btn = QPushButton("Traiter par IA & Rédiger")
    ai_btn.setObjectName("PrimaryButton")
    ai_btn.setProperty("actionId", "DataAiSynthesizeButton")
    ai_btn.setToolTip(
        "Analyser les données brutes via un LLM (GraphEngine) puis rédiger "
        "les fiches structurées (Synthesizer)"
    )
    open_file_btn = QPushButton("Ouvrir le fichier")
    open_file_btn.setObjectName("DataOpenFileButton")
    open_file_btn.setEnabled(False)
    open_btn = QPushButton("Ouvrir le dossier")
    open_btn.setObjectName("DataOpenFolderButton")
    clear_btn = QPushButton("Vider les données")
    clear_btn.setObjectName("DangerButton")
    bar.addWidget(roots_label, 1)
    for btn in (ai_btn, open_file_btn, open_btn, clear_btn):
        bar.addWidget(btn)
    layout.addLayout(bar)

    splitter = QSplitter(Qt.Orientation.Horizontal)
    tree = QTreeView()
    tree.setHeaderHidden(True)
    tree.setAlternatingRowColors(True)
    model = QStandardItemModel()
    tree.setModel(model)
    preview = MarkdownPreviewPane(toggle_name="DataMarkdownToggle")
    splitter.addWidget(tree)
    splitter.addWidget(preview)
    splitter.setStretchFactor(0, 1)
    splitter.setStretchFactor(1, 2)
    layout.addWidget(splitter, 1)
    worker_slot: list[AiSynthesisWorker | None] = [None]

    def _reload() -> None:
        populate_tree(model, data_roots(workspace, uid))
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

    def _on_ai_done(outcome: AiSynthesisOutcome) -> None:
        _reload()
        idx_md = outcome.vault_dir / "00_Index.md"
        if idx_md.is_file():
            preview.set_content(
                readable_preview(idx_md), suffix=".md", auto_markdown=True
            )

    def _run_ai() -> None:
        launch_ai_synthesis(
            widget, workspace, uid, index_file_path(tree.currentIndex()),
            ai_btn, worker_slot, _on_ai_done,
        )

    def _clear_data() -> None:
        if confirm_clear_universe(widget, workspace, universe):
            _reload()
            if on_change is not None:
                on_change()

    ai_btn.clicked.connect(_run_ai)
    open_file_btn.clicked.connect(lambda: _open_file())
    open_btn.clicked.connect(_open_folder)
    clear_btn.clicked.connect(_clear_data)
    tree.doubleClicked.connect(_open_file)
    _reload()
    if (sel := tree.selectionModel()) is not None:
        def _on_sel(_s: QItemSelection, _d: QItemSelection) -> None:
            path = index_file_path(tree.currentIndex())
            open_file_btn.setEnabled(path is not None)
            preview.set_content(
                readable_preview(path) if path else "",
                suffix=path.suffix if path else "",
                auto_markdown=True,
            )

        sel.selectionChanged.connect(_on_sel)
    return widget
