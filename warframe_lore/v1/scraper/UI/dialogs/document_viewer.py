"""Modal document reader hydrating offloaded blob content with URL/file actions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..formatting import coerce_score
from ..style import apply_theme
from .responsive import fit_to_screen


def resolve_document_body(
    doc: dict[str, Any], workspace: Any = None
) -> tuple[str, Path | None]:
    """Return full hydrated text and optional local blob path for one document."""
    ws_path = getattr(workspace, "path", None)
    base = ws_path.parent if isinstance(ws_path, Path) else Path("data/v1")
    paths: list[Path] = []
    if bp := str(doc.get("blobPath") or "").strip():
        paths.append(Path(bp) if Path(bp).is_absolute() else base / bp)
    if br := str(doc.get("blobRef") or "").strip():
        paths.append(base / "blobs" / br)
    for path in paths:
        if path.is_file():
            try:
                if text := path.read_text(encoding="utf-8"):
                    return text, path
            except OSError:
                pass
    inline = str(
        doc.get("content_markdown") or doc.get("content") or doc.get("excerpt") or ""
    )
    return inline, None


class DocumentViewerDialog(QDialog):
    """Readable modal viewer for one scraped document with search and quick actions."""

    def __init__(
        self,
        doc: dict[str, Any],
        workspace: Any = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.doc = doc
        self.body_text, self.blob_path = resolve_document_body(doc, workspace)
        self.url = str(doc.get("url") or doc.get("page_url") or "").strip()
        title = str(doc.get("title") or "Document sans titre")
        self.setWindowTitle(f"Document — {title}")
        apply_theme(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        card = QFrame()
        card.setStyleSheet(
            "QFrame{background:#ffffff;border:1px solid #cbd5e1;border-radius:6px;}"
        )
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(10, 8, 10, 8)
        c_lay.setSpacing(4)
        c_lay.addWidget(QLabel(f"<b>{title}</b>", wordWrap=True))
        pct = int(coerce_score(doc.get("relevance", 0)) * 100)
        parts = [
            f"Type : {doc.get('docType') or doc.get('format') or '—'}",
            f"Langue : {doc.get('language') or '—'}",
            f"Pertinence : {pct} %",
            f"Taille : {len(self.body_text):,} car.",
        ]
        if doc.get("category"):
            parts.append(f"Catégorie : {doc['category']}")
        c_lay.addWidget(
            QLabel("  ·  ".join(parts), objectName="MutedHint", wordWrap=True)
        )
        if self.url:
            c_lay.addWidget(QLabel(self.url, objectName="MutedHint", wordWrap=True))
        layout.addWidget(card)

        self.find_input = QLineEdit(
            objectName="DocViewerFindInput", clearButtonEnabled=True
        )
        self.find_input.setPlaceholderText("Rechercher dans le document...")
        self.find_input.textChanged.connect(self._find_text)
        self.find_input.returnPressed.connect(
            lambda: self._find_text(self.find_input.text())
        )
        layout.addWidget(self.find_input)

        self.viewer = QPlainTextEdit(objectName="DataPreview", readOnly=True)
        self.viewer.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.viewer.setPlainText(self.body_text or "(Document vide)")
        layout.addWidget(self.viewer, 1)

        btns = QHBoxLayout()
        is_http, has_blob = self.url.startswith(("http://", "https://")), bool(
            self.blob_path
        )
        specs = (
            ("Ouvrir l'URL", "DocViewerOpenUrlBtn", is_http, self._open_url),
            ("Ouvrir le fichier", "DocViewerOpenFileBtn", has_blob, self._open_file),
            ("Copier le texte", "DocViewerCopyBtn", True, self._copy_text),
        )
        for text, name, enabled, fn in specs:
            btn = QPushButton(text, objectName=name, enabled=enabled)
            btn.clicked.connect(fn)
            btns.addWidget(btn)
        btns.addStretch(1)
        close_btn = QPushButton("Fermer", objectName="DocViewerCloseBtn")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        layout.addLayout(btns)
        fit_to_screen(self, ideal_width=920, ideal_height=680)

    def _find_text(self, query: str) -> None:
        needle = query.strip()
        if needle and not self.viewer.find(needle):
            cur = self.viewer.textCursor()
            cur.movePosition(cur.MoveOperation.Start)
            self.viewer.setTextCursor(cur)
            self.viewer.find(needle)

    def _open_url(self) -> None:
        QDesktopServices.openUrl(QUrl(self.url))

    def _open_file(self) -> None:
        if self.blob_path is not None and self.blob_path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.blob_path.resolve())))

    def _copy_text(self) -> None:
        if (cb := QApplication.clipboard()) is not None:
            cb.setText(self.body_text)
