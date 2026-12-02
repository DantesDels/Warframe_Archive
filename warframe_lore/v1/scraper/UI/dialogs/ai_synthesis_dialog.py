"""Modal dialog configuring LLM endpoint/model before AI data synthesis."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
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
    discover_reachable_endpoint,
    inspect_run_queue,
    normalize_openai_endpoint,
    probe_llm_models,
)
from ..views.data.ai_synthesis_form import (
    append_status_and_buttons,
    populate_ai_synthesis_form,
)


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
    hybrid_prose_check: QCheckBox
    blueprint_input: QLineEdit
    bp_btn: QPushButton
    status_label: QLabel

    def __init__(
        self, parent: QWidget | None, run_dir: Path, saved: dict[str, Any] | None = None
    ) -> None:
        super().__init__(parent)
        self._run_dir, self.result_config = run_dir, None
        self.setWindowTitle("Traitement IA & Rédaction des données")
        self.setModal(True)
        self.setMinimumWidth(660)
        apply_theme(self)
        layout, form = QVBoxLayout(self), QFormLayout()
        self.queue_label = QLabel()
        self.queue_label.setWordWrap(True)
        layout.addWidget(self.queue_label)
        populate_ai_synthesis_form(self, form, saved or {})
        layout.addLayout(form)
        self._refresh_queue_summary()
        buttons = append_status_and_buttons(self, layout)
        buttons.accepted.connect(lambda: self._submit(verify_live=True))
        buttons.rejected.connect(self.reject)
        self.batch_spin.valueChanged.connect(lambda _v: self._refresh_queue_summary())
        self.detect_btn.clicked.connect(self._auto_detect)
        self.probe_btn.clicked.connect(self._probe)
        self.bp_btn.clicked.connect(self._browse_blueprint)

    def _refresh_queue_summary(self) -> None:
        tot, done, rem = inspect_run_queue(self._run_dir, self.batch_spin.value())
        self.queue_label.setText(
            f"Run : {self._run_dir.name} — {tot} chunks ({done} faits, "
            f"{tot - done} restants ≈ {rem} lots)."
        )

    def _auto_detect(self) -> None:
        try:
            url, models, orig = discover_reachable_endpoint(
                self.endpoint_input.text(), self.api_key_input.text()
            )
            self.endpoint_input.setText(url)
            self._apply_models(models, f"Détecté ({orig}) : {len(models)} modèle(s).")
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
        filt = "*.yaml *.yml *.json"
        if p := QFileDialog.getOpenFileName(self, "Blueprint", "", filt)[0]:
            self.blueprint_input.setText(p)

    def _submit(self, *, verify_live: bool = False) -> None:
        ep = normalize_openai_endpoint(self.endpoint_input.text())
        self.endpoint_input.setText(ep)
        key = self.api_key_input.text().strip()
        model = self.model_combo.currentText().strip()
        if verify_live:
            try:
                ep, models, _ = discover_reachable_endpoint(ep, key)
                model = model or (models[0] if models else "default")
                self.endpoint_input.setText(ep)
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
            hybrid_prose=self.hybrid_prose_check.isChecked(),
            blueprint_path=Path(bp) if bp else None,
        )
        self.accept()

    def _set_status(self, message: str, *, error: bool) -> None:
        self.status_label.setStyleSheet(f"color: {'#b91c1c' if error else '#15803d'};")
        self.status_label.setText(message)
        self.status_label.setVisible(True)
