"""Modal dialog for universe synchronization sorting and narrative scope."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ...discovery.sync_scope import SyncOptions
from ..style import apply_theme

_SORT_ITEMS: tuple[tuple[str, str], ...] = (
    ("Pertinence (score décroissant)", "score"),
    ("Autorité des sources", "authority"),
    ("Fraîcheur / actualité", "freshness"),
    ("Titre (A → Z)", "title"),
)

_SCOPE_ITEMS: tuple[tuple[str, str], ...] = (
    ("Standard (univers principal)", "standard"),
    ("Prequels & Sequels (préquelles, suites, origines)", "prequels_sequels"),
    ("Arc narratif spécifique", "arc"),
)


class SyncOptionsDialog(QDialog):
    """Configure candidate sorting and narrative scope before synchronizing."""

    def __init__(
        self,
        parent: QWidget | None,
        universe_name: str,
        initial: SyncOptions | None = None,
    ) -> None:
        super().__init__(parent)
        opts = initial or SyncOptions()
        self.setWindowTitle(f"Synchroniser — {universe_name}")
        self.setMinimumWidth(440)
        apply_theme(self)
        layout = QVBoxLayout(self)
        hint = QLabel(
            "Choisissez l'ordre de tri des résultats et le périmètre narratif "
            "à explorer pour cette synchronisation."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        form = QFormLayout()
        self.sort_combo = QComboBox()
        for label, value in _SORT_ITEMS:
            self.sort_combo.addItem(label, value)
        self._select_data(self.sort_combo, opts.sort_by)
        form.addRow("Tri des résultats", self.sort_combo)

        self.scope_combo = QComboBox()
        for label, value in _SCOPE_ITEMS:
            self.scope_combo.addItem(label, value)
        self._select_data(self.scope_combo, opts.scope_mode)
        form.addRow("Périmètre narratif", self.scope_combo)

        self.arc_input = QLineEdit(opts.arc_focus)
        self.arc_input.setPlaceholderText(
            "Ex : Guerre ancienne, Saga des Origines, Arc final..."
        )
        form.addRow("Arc narratif ciblé", self.arc_input)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._ok_btn.setText("Synchroniser")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.scope_combo.currentIndexChanged.connect(self._sync_arc_state)
        self.arc_input.textChanged.connect(self._sync_arc_state)
        self._sync_arc_state()

    def selected_options(self) -> SyncOptions:
        scope = str(self.scope_combo.currentData() or "standard")
        return SyncOptions(
            sort_by=str(self.sort_combo.currentData() or "score"),
            scope_mode=scope,
            arc_focus=self.arc_input.text().strip() if scope == "arc" else "",
        )

    def _sync_arc_state(self) -> None:
        is_arc = str(self.scope_combo.currentData() or "") == "arc"
        self.arc_input.setEnabled(is_arc)
        self._ok_btn.setEnabled((not is_arc) or bool(self.arc_input.text().strip()))

    @staticmethod
    def _select_data(combo: QComboBox, value: str) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)


def prompt_sync_options(
    parent: QWidget | None,
    universe_name: str,
    initial: SyncOptions | None = None,
) -> SyncOptions | None:
    """Open the sync options dialog and return chosen options or None if cancelled."""
    dialog = SyncOptionsDialog(parent, universe_name, initial)
    return dialog.selected_options() if dialog.exec() else None
