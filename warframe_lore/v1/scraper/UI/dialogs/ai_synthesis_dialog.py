"""Modal dialog configuring LLM endpoint/model before AI data synthesis."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..style import apply_theme
from ..views.data.ai_pipeline import (
    AiSynthesisConfig,
    count_run_chunks,
    discover_reachable_endpoint,
    normalize_openai_endpoint,
    probe_llm_models,
)
from ..views.data.ai_synthesis_form import populate_ai_synthesis_form


class AiSynthesisDialog(QDialog):
    """Configure OpenAI-compatible LLM & blueprint before running AI synthesis."""

    endpoint_input: QLineEdit
    detect_btn: QPushButton
    probe_btn: QPushButton
    model_combo: QComboBox
    api_key_input: QLineEdit
    max_calls_spin: QSpinBox
    max_tokens_spin: QSpinBox
    batch_spin: QSpinBox
    blueprint_input: QLineEdit
    bp_btn: QPushButton

    def __init__(
        self, parent: QWidget | None, run_dir: Path, saved: dict[str, Any] | None = None
    ) -> None:
        super().__init__(parent)
        self.result_config: AiSynthesisConfig | None = None
        self.setWindowTitle("Traitement IA & Rédaction des données")
        self.setModal(True)
        self.setMinimumWidth(640)
        apply_theme(self)
        layout, form = QVBoxLayout(self), QFormLayout()
        n_chunks = count_run_chunks(run_dir)
        hint = QLabel(f"Run : {run_dir.name} — {n_chunks} chunks RAG.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        populate_ai_synthesis_form(self, form, saved or {})
        layout.addLayout(form)
        self.status_label = QLabel()
        self.status_label.setObjectName("AiProbeStatus")
        self.status_label.setWordWrap(True)
        self.status_label.setVisible(False)
        layout.addWidget(self.status_label)
        buttons, role = QDialogButtonBox(), QDialogButtonBox.ButtonRole
        ok = buttons.addButton("Lancer le traitement IA", role.AcceptRole)
        buttons.addButton("Annuler", role.RejectRole)
        if isinstance(ok, QPushButton):
            ok.setObjectName("PrimaryButton")
        buttons.accepted.connect(lambda: self._submit(verify_live=True))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.detect_btn.clicked.connect(self._auto_detect)
        self.probe_btn.clicked.connect(self._probe)
        self.bp_btn.clicked.connect(self._browse_blueprint)

    def _auto_detect(self) -> None:
        try:
            url, models, origin = discover_reachable_endpoint(
                self.endpoint_input.text(), self.api_key_input.text()
            )
            self.endpoint_input.setText(url)
            self._apply_models(models, f"Détecté ({origin}) : {len(models)} modèle(s).")
        except Exception as exc:  # noqa: BLE001
            self._set_status(str(exc), error=True)

    def _probe(self) -> None:
        ep = normalize_openai_endpoint(self.endpoint_input.text())
        self.endpoint_input.setText(ep)
        try:
            models = probe_llm_models(ep, self.api_key_input.text())
            self._apply_models(models, f"OK ({ep}) — {len(models)} modèle(s).")
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Serveur IA injoignable ({ep}) : {exc}", error=True)

    def _apply_models(self, models: list[str], msg: str) -> None:
        cur = self.model_combo.currentText().strip()
        self.model_combo.clear()
        self.model_combo.addItems(models)
        self.model_combo.setCurrentText(cur if cur in models else models[0])
        self._set_status(msg, error=False)

    def _browse_blueprint(self) -> None:
        filt = "Blueprints (*.yaml *.yml *.json)"
        if picked := QFileDialog.getOpenFileName(self, "Blueprint", "", filt)[0]:
            self.blueprint_input.setText(picked)

    def _submit(self, *, verify_live: bool = False) -> None:
        ep = normalize_openai_endpoint(self.endpoint_input.text())
        self.endpoint_input.setText(ep)
        key = self.api_key_input.text().strip()
        model = self.model_combo.currentText().strip()
        if verify_live:
            try:
                ep, models, _ = discover_reachable_endpoint(ep, key)
                self.endpoint_input.setText(ep)
                model = model or (models[0] if models else "default")
                self.model_combo.setCurrentText(model)
            except Exception as exc:  # noqa: BLE001
                return self._set_status(str(exc), error=True)
        if not ep or not model:
            return self._set_status("Endpoint et modèle IA requis.", error=True)
        bp = self.blueprint_input.text().strip()
        self.result_config = AiSynthesisConfig(
            endpoint=ep,
            model=model,
            api_key=key,
            max_calls=self.max_calls_spin.value(),
            max_tokens=self.max_tokens_spin.value(),
            batch_size=self.batch_spin.value(),
            blueprint_path=Path(bp) if bp else None,
        )
        self.accept()

    def _set_status(self, message: str, *, error: bool) -> None:
        self.status_label.setStyleSheet(f"color: {'#b91c1c' if error else '#15803d'};")
        self.status_label.setText(message)
        self.status_label.setVisible(True)
