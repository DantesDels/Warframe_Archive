"""Widget builder for AiSynthesisDialog keeping PySide6 types explicit."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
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
    dlg.batch_spin.setRange(1, 30)
    dlg.batch_spin.setValue(max(1, int(cfg.get("batch_size", 12) or 12)))

    dlg.hybrid_prose_check = QCheckBox(
        "Rédaction encyclopédique IA activée"
    )
    dlg.hybrid_prose_check.setObjectName("AiHybridProseCheck")
    dlg.hybrid_prose_check.setChecked(bool(cfg.get("hybrid_prose", True)))

    dlg.depth_mode_combo = QComboBox()
    dlg.depth_mode_combo.setObjectName("AiDepthModeCombo")
    dlg.depth_mode_combo.addItem("Rapide par lots (fast_batch)", "fast_batch")
    dlg.depth_mode_combo.addItem("Grimoire profond RAG (deep_rag)", "deep_rag")
    saved_depth = str(cfg.get("depth_mode") or "fast_batch")
    dlg.depth_mode_combo.setCurrentIndex(1 if saved_depth == "deep_rag" else 0)

    dlg.narrator_input = QLineEdit(str(cfg.get("narrator_persona") or ""))
    dlg.narrator_input.setObjectName("AiNarratorInput")
    dlg.narrator_input.setPlaceholderText("Optionnel : persona narrateur du Grimoire")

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
        ("Mode rédaction :", dlg.hybrid_prose_check),
        ("Profondeur :", dlg.depth_mode_combo),
        ("Persona narrateur :", dlg.narrator_input),
        ("Blueprint YAML :", bp_row),
    ):
        form.addRow(lbl, item)


def extract_form_kwargs(
    dlg: Any, endpoint: str, model: str, api_key: str
) -> dict[str, Any]:
    """Read validated widget values into ``AiSynthesisConfig`` keyword arguments."""
    bp = dlg.blueprint_input.text().strip()
    return {
        "endpoint": endpoint,
        "model": model,
        "api_key": api_key,
        "max_calls": dlg.max_calls_spin.value(),
        "max_tokens": dlg.max_tokens_spin.value(),
        "batch_size": dlg.batch_spin.value(),
        "hybrid_prose": dlg.hybrid_prose_check.isChecked(),
        "depth_mode": str(dlg.depth_mode_combo.currentData() or "fast_batch"),
        "narrator_persona": dlg.narrator_input.text().strip(),
        "blueprint_path": bp or None,
    }


def append_status_and_buttons(dlg: Any, layout: QVBoxLayout) -> QDialogButtonBox:
    """Attach the status banner and Accept/Reject button bar onto ``layout``."""
    dlg.status_label = QLabel()
    dlg.status_label.setObjectName("AiProbeStatus")
    dlg.status_label.setWordWrap(True)
    dlg.status_label.setVisible(False)
    layout.addWidget(dlg.status_label)
    buttons, role = QDialogButtonBox(), QDialogButtonBox.ButtonRole
    ok = buttons.addButton("Lancer le traitement IA", role.AcceptRole)
    buttons.addButton("Annuler", role.RejectRole)
    if isinstance(ok, QPushButton):
        ok.setObjectName("PrimaryButton")
    layout.addWidget(buttons)
    return buttons


def _row(field: QLineEdit, *buttons: QPushButton) -> QHBoxLayout:
    box = QHBoxLayout()
    box.addWidget(field, 1)
    for btn in buttons:
        box.addWidget(btn)
    return box
