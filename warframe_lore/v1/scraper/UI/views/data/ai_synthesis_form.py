"""Widget builder for AiSynthesisDialog keeping PySide6 types explicit."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
)


def populate_ai_synthesis_form(
    dlg: Any, form: QFormLayout, cfg: dict[str, Any]
) -> None:
    """Create and attach all input widgets onto ``dlg`` and ``form``."""
    ep_def = str(cfg.get("endpoint") or "http://127.0.0.1:8080/v1")
    dlg.endpoint_input = QLineEdit(ep_def)
    dlg.endpoint_input.setObjectName("AiEndpointInput")
    dlg.detect_btn = QPushButton("Auto local")
    dlg.detect_btn.setObjectName("AiDetectButton")
    dlg.probe_btn = QPushButton("Tester & lister")
    dlg.probe_btn.setObjectName("AiProbeButton")

    dlg.model_combo = QComboBox()
    dlg.model_combo.setEditable(True)
    dlg.model_combo.setObjectName("AiModelCombo")
    dlg.model_combo.setCurrentText(str(cfg.get("model") or ""))

    dlg.api_key_input = QLineEdit()
    dlg.api_key_input.setObjectName("AiApiKeyInput")
    dlg.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
    dlg.api_key_input.setPlaceholderText("Optionnel (ignoré en local)")

    calls = max(0, int(cfg.get("max_calls", 50) if "max_calls" in cfg else 50))
    dlg.max_calls_spin = QSpinBox()
    dlg.max_calls_spin.setRange(0, 100_000)
    dlg.max_calls_spin.setSpecialValueText("Illimité (0)")
    dlg.max_calls_spin.setValue(calls)

    toks = max(0, int(cfg.get("max_tokens", 0) or 0))
    dlg.max_tokens_spin = QSpinBox()
    dlg.max_tokens_spin.setRange(0, 50_000_000)
    dlg.max_tokens_spin.setSingleStep(10_000)
    dlg.max_tokens_spin.setSpecialValueText("Illimité (0)")
    dlg.max_tokens_spin.setValue(toks)

    dlg.batch_spin = QSpinBox()
    dlg.batch_spin.setRange(1, 12)
    dlg.batch_spin.setValue(max(1, int(cfg.get("batch_size", 6) or 6)))

    dlg.blueprint_input = QLineEdit()
    dlg.blueprint_input.setObjectName("AiBlueprintInput")
    dlg.blueprint_input.setPlaceholderText("Vide = blueprint universel par défaut")
    dlg.bp_btn = QPushButton("Parcourir…")

    ep_row = _row(dlg.endpoint_input, dlg.detect_btn, dlg.probe_btn)
    bp_row = _row(dlg.blueprint_input, dlg.bp_btn)
    for lbl, item in (
        ("Endpoint OpenAI :", ep_row),
        ("Modèle IA :", dlg.model_combo),
        ("Clé API :", dlg.api_key_input),
        ("Appels LLM max :", dlg.max_calls_spin),
        ("Tokens max :", dlg.max_tokens_spin),
        ("Chunks / appel :", dlg.batch_spin),
        ("Blueprint YAML :", bp_row),
    ):
        form.addRow(lbl, item)


def _row(field: QLineEdit, *buttons: QPushButton) -> QHBoxLayout:
    box = QHBoxLayout()
    box.addWidget(field, 1)
    for btn in buttons:
        box.addWidget(btn)
    return box
