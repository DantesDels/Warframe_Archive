"""Reusable dual Raw / rendered Markdown preview widget for Data & Documents."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

_MD_DOC_CSS = (
    "body { color: #0f172a; font-family: 'Segoe UI', system-ui, sans-serif;"
    " font-size: 13px; line-height: 1.5; }"
    "h1, h2, h3 { color: #1e293b; margin-top: 12px; margin-bottom: 6px; }"
    "code, pre { background-color: #f1f5f9; color: #0f172a;"
    " font-family: Consolas, 'Courier New', monospace; }"
    "blockquote { color: #475569; margin-left: 12px; }"
    "a { color: #1d4ed8; }"
)
_FENCED_SUFFIXES = {
    ".json": "json",
    ".jsonl": "json",
    ".sql": "sql",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".xml": "xml",
    ".csv": "csv",
}


class MarkdownPreviewPane(QWidget):
    """Dual raw-text and rendered-Markdown previewer with one-click toggle."""

    def __init__(
        self,
        *,
        placeholder: str = "Sélectionnez un fichier pour afficher son contenu.",
        toggle_name: str = "DataMarkdownToggle",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._raw_text = ""
        self._suffix = ""
        self._md_dirty = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        bar = QHBoxLayout()
        bar.setContentsMargins(2, 0, 2, 0)
        self.mode_hint = QLabel("Affichage : Texte brut", objectName="MutedHint")
        self.toggle_btn = QPushButton(
            "Aperçu Markdown", objectName=toggle_name, checkable=True
        )
        self.toggle_btn.setToolTip(
            "Basculer entre l'affichage texte brut et le rendu Markdown"
        )
        self.toggle_btn.toggled.connect(self._on_mode_toggled)
        bar.addWidget(self.mode_hint)
        bar.addStretch(1)
        bar.addWidget(self.toggle_btn)
        layout.addLayout(bar)

        self.raw_view = QPlainTextEdit(objectName="DataPreview", readOnly=True)
        self.raw_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.raw_view.setPlaceholderText(placeholder)

        self.md_view = QTextBrowser(objectName="MarkdownPreview")
        self.md_view.setOpenExternalLinks(True)
        self.md_view.setStyleSheet(
            "QTextBrowser#MarkdownPreview { background: #ffffff; color: #0f172a;"
            " border: 1px solid #cbd5e1; border-radius: 4px; padding: 10px; }"
        )
        self.md_view.document().setDefaultStyleSheet(_MD_DOC_CSS)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.raw_view)
        self.stack.addWidget(self.md_view)
        layout.addWidget(self.stack, 1)

    def _render_markdown(self) -> None:
        if not self._md_dirty:
            return
        fence = _FENCED_SUFFIXES.get(self._suffix.lower(), "")
        if fence and self._raw_text.strip():
            md_src = f"```{fence}\n{self._raw_text}\n```"
        else:
            md_src = self._raw_text
        self.md_view.setMarkdown(md_src)
        self._md_dirty = False

    def _on_mode_toggled(self, checked: bool) -> None:
        if checked:
            self._render_markdown()
            self.stack.setCurrentWidget(self.md_view)
            self.mode_hint.setText("Affichage : Markdown rendu")
        else:
            self.stack.setCurrentWidget(self.raw_view)
            self.mode_hint.setText("Affichage : Texte brut")

    def set_content(
        self, text: str, *, suffix: str = "", auto_markdown: bool = False
    ) -> None:
        """Load new text into the previewer, optionally auto-enabling Markdown."""
        self._raw_text = text
        self._suffix = suffix
        self._md_dirty = True
        self.raw_view.setPlainText(text)
        if auto_markdown and suffix.lower() in {".md", ".markdown"}:
            self.toggle_btn.setChecked(True)
        if self.toggle_btn.isChecked():
            self._render_markdown()

    def is_markdown_mode(self) -> bool:
        return bool(self.toggle_btn.isChecked())

    def set_markdown_mode(self, enabled: bool) -> None:
        self.toggle_btn.setChecked(enabled)

    def find_text(self, query: str) -> None:
        """Find next occurrence of ``query`` in the active view (raw or Markdown)."""
        needle = query.strip()
        if not needle:
            return
        active: QPlainTextEdit | QTextBrowser = (
            self.md_view if self.toggle_btn.isChecked() else self.raw_view
        )
        if not active.find(needle):
            cur = active.textCursor()
            cur.movePosition(cur.MoveOperation.Start)
            active.setTextCursor(cur)
            active.find(needle)
