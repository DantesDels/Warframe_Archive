"""Guided modal dialog to add a manual source or candidate (URL, file, folder)."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..manual_import import infer_source_kind, normalize_location
from ..security import validate_import
from ..style import apply_theme

_KIND_CHOICES = (
    ("Site web", "website"),
    ("Wiki", "wiki"),
    ("Dépôt GitHub", "github"),
    ("API", "api"),
    ("Flux RSS / Atom", "feed"),
    ("Document local", "document"),
    ("Dossier local", "local_directory"),
)


class AddSourceDialog(QDialog):
    """Modal dialog for adding a manual URL, local file or local folder."""

    def __init__(
        self, parent: QWidget | None = None, *, mode: str = "source"
    ) -> None:
        super().__init__(parent)
        self._user_picked_kind = False
        self.result_payload: dict[str, Any] | None = None
        is_cand = mode == "candidate"
        self.setWindowTitle(
            "Ajouter un candidat manuel" if is_cand else "Ajouter une source manuelle"
        )
        self.setModal(True)
        self.setMinimumWidth(560)
        apply_theme(self)
        layout, form, loc_row = QVBoxLayout(self), QFormLayout(), QHBoxLayout()
        self.location_input = QLineEdit(objectName="ManualLocationInput")
        self.location_input.setPlaceholderText(
            "https://wiki.exemple.com/w/Page  ou  C:\\chemin\\fichier.md"
        )
        self.file_btn = QPushButton("Fichier…", objectName="ManualBrowseFileButton")
        self.dir_btn = QPushButton("Dossier…", objectName="ManualBrowseDirButton")
        loc_row.addWidget(self.location_input, 1)
        loc_row.addWidget(self.file_btn)
        loc_row.addWidget(self.dir_btn)
        form.addRow("Emplacement :", loc_row)

        self.kind_combo = QComboBox(objectName="ManualKindCombo")
        for label, key in _KIND_CHOICES:
            self.kind_combo.addItem(label, key)
        form.addRow("Type :", self.kind_combo)

        self.categories_input = QLineEdit(objectName="ManualCategoriesInput")
        self.categories_input.setPlaceholderText(
            "Optionnel (wiki) : ex. Quest, Lore, Characters"
        )
        form.addRow("Catégories wiki :", self.categories_input)

        self.promote_check: QCheckBox | None = None
        if is_cand:
            self.promote_check = QCheckBox(
                "Activer immédiatement comme source", objectName="ManualPromoteCheck"
            )
            form.addRow("", self.promote_check)
        layout.addLayout(form)

        self.error_label = QLabel(objectName="ErrorLabel", wordWrap=True, visible=False)
        self.error_label.setStyleSheet("color: #b91c1c;")
        layout.addWidget(self.error_label)
        buttons = QDialogButtonBox()
        ok_btn = buttons.addButton("Ajouter", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Annuler", QDialogButtonBox.ButtonRole.RejectRole)
        if isinstance(ok_btn, QPushButton):
            ok_btn.setObjectName("PrimaryButton")
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.location_input.textChanged.connect(self._on_location_changed)
        self.kind_combo.activated.connect(self._mark_kind_manual)
        self.kind_combo.currentIndexChanged.connect(self._sync_categories_state)
        self.file_btn.clicked.connect(self._browse_file)
        self.dir_btn.clicked.connect(self._browse_dir)
        self._sync_categories_state()

    def _mark_kind_manual(self, _idx: int) -> None:
        self._user_picked_kind = True

    def _on_location_changed(self, text: str) -> None:
        self.error_label.setVisible(False)
        if self._user_picked_kind or not text.strip():
            return
        idx = self.kind_combo.findData(infer_source_kind(normalize_location(text)))
        if idx >= 0:
            self.kind_combo.setCurrentIndex(idx)

    def _sync_categories_state(self) -> None:
        self.categories_input.setEnabled(self.kind_combo.currentData() == "wiki")

    def _browse_file(self) -> None:
        if path := QFileDialog.getOpenFileName(self, "Choisir un fichier")[0]:
            self._user_picked_kind = False
            self.location_input.setText(path)

    def _browse_dir(self) -> None:
        if path := QFileDialog.getExistingDirectory(self, "Choisir un dossier"):
            self._user_picked_kind = False
            self.location_input.setText(path)

    def _submit(self) -> None:
        location = normalize_location(self.location_input.text())
        if not location:
            self._show_error("Saisissez une URL ou choisissez un fichier/dossier.")
            return
        allowed, reason = validate_import(location)
        if not allowed:
            self._show_error(reason)
            return
        kind = str(self.kind_combo.currentData() or infer_source_kind(location))
        cats = (
            [c.strip() for c in self.categories_input.text().split(",") if c.strip()]
            if kind == "wiki" else []
        )
        self.result_payload = {
            "location": location, "kind": kind, "categories": cats,
            "promote": bool(self.promote_check and self.promote_check.isChecked()),
        }
        self.accept()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setVisible(True)
