"""Action helpers and background AI synthesis launcher for the Data tab."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QMessageBox, QPushButton, QWidget

from .ai_pipeline import (
    AiSynthesisConfig,
    AiSynthesisOutcome,
    find_latest_run,
    run_ai_synthesis,
)
from .cleanup import clear_universe_data, export_dir_for


class AiSynthesisWorker(QThread):
    """Run GraphEngine + ObsidianSynthesizer off the UI thread with cooperative stop."""

    finished_ok = Signal(object)
    failed = Signal(str)
    status_text = Signal(str)

    def __init__(
        self, run_dir: Path, config: AiSynthesisConfig, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._run_dir = run_dir
        self._config = config
        self.stop_event = Event()

    def request_stop(self) -> None:
        """Signal GraphEngine/Synthesizer to stop cleanly after the active batch."""
        self.stop_event.set()

    def run(self) -> None:
        try:
            outcome = run_ai_synthesis(
                self._run_dir,
                self._config,
                on_progress=lambda d, t, e: self.status_text.emit(
                    f"⏹ Arrêter ({d}/{t} lots · {e} ent.)"
                ),
                on_stage_status=lambda txt: self.status_text.emit(txt),
                stop_event=self.stop_event,
            )
            self.finished_ok.emit(outcome)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


def load_llm_preferences(workspace: Any, universe_id: str) -> dict[str, Any]:
    """Load saved AI synthesis settings without inheriting tiny P2 budgets."""
    if not hasattr(workspace, "capabilities_for"):
        return {}
    caps = workspace.capabilities_for(universe_id) or {}
    saved = dict(caps.get("ai_synthesis") or {})
    if saved:
        return saved
    legacy = caps.get("graph_rag") or {}
    return {
        "endpoint": str(legacy.get("endpoint") or "http://127.0.0.1:8080/v1"),
        "model": str(legacy.get("model") or ""),
        "max_calls": 50,
        "max_tokens": 0,
        "batch_size": 6,
        "hybrid_prose": False,
    }


def persist_llm_preferences(
    workspace: Any, universe_id: str, config: AiSynthesisConfig
) -> None:
    """Save non-secret AI synthesis settings onto universe capabilities."""
    if not hasattr(workspace, "capabilities_for"):
        return
    caps = dict(workspace.capabilities_for(universe_id))
    caps["ai_synthesis"] = {
        "endpoint": config.endpoint,
        "model": config.model,
        "max_calls": config.max_calls,
        "max_tokens": config.max_tokens,
        "batch_size": config.batch_size,
        "hybrid_prose": config.hybrid_prose,
    }
    if hasattr(workspace, "set_capabilities"):
        workspace.set_capabilities(universe_id, caps)


def launch_ai_synthesis(
    parent: QWidget,
    workspace: Any,
    universe_id: str,
    selected_file: Path | None,
    ai_btn: QPushButton,
    worker_slot: list[AiSynthesisWorker | None],
    on_done: Callable[[AiSynthesisOutcome], None],
) -> None:
    """Start AI synthesis or request cooperative stop if a worker is already active."""
    active = worker_slot[0]
    if active is not None and active.isRunning():
        active.request_stop()
        ai_btn.setEnabled(False)
        ai_btn.setText("Arrêt après ce lot…")
        return
    run_dir = find_latest_run(export_dir_for(workspace, universe_id), selected_file)
    if run_dir is None:
        QMessageBox.information(
            parent, "Traitement IA", "Aucun run brut trouvé pour cet univers."
        )
        return
    from ...dialogs.ai_synthesis_dialog import AiSynthesisDialog

    prefs = load_llm_preferences(workspace, universe_id)
    dlg = AiSynthesisDialog(parent, run_dir, prefs)
    if not dlg.exec() or dlg.result_config is None:
        return
    persist_llm_preferences(workspace, universe_id, dlg.result_config)
    ai_btn.setText("⏹ Arrêter (démarrage…)")
    worker = AiSynthesisWorker(run_dir, dlg.result_config, parent)
    worker_slot[0] = worker

    def _reset_btn() -> None:
        worker_slot[0] = None
        ai_btn.setEnabled(True)
        ai_btn.setText("Traiter par IA & Rédiger")

    def _finish(outcome: AiSynthesisOutcome) -> None:
        _reset_btn()
        on_done(outcome)
        QMessageBox.information(
            parent, "Synthèse IA terminée", format_synthesis_summary(outcome)
        )

    def _fail(msg: str) -> None:
        _reset_btn()
        QMessageBox.critical(parent, "Erreur traitement IA", msg)

    worker.status_text.connect(ai_btn.setText)
    worker.finished_ok.connect(_finish)
    worker.failed.connect(_fail)
    worker.start()


def format_synthesis_summary(outcome: AiSynthesisOutcome) -> str:
    """Build a concise French summary message for a completed AI synthesis run."""
    return (
        f"Synthèse IA terminée dans :\n{outcome.vault_dir}\n\n"
        f"• Entités : {outcome.entities}  |  Relations : {outcome.relations}\n"
        f"• Notes écrites : {outcome.written}  |  À jour : {outcome.up_to_date}"
        f"  |  Verrouillées : {outcome.locked}\n"
        f"• Appels LLM : {outcome.llm_calls}  |  Tokens : {outcome.tokens_used}"
    )


def confirm_clear_universe(
    parent: QWidget, workspace: Any, universe: dict[str, Any]
) -> bool:
    """Ask confirmation and reset collected/exported data for one universe."""
    uid, name = str(universe["id"]), str(universe.get("name") or universe["id"])
    msg = (
        f"Réinitialiser toutes les données collectées pour « {name} » ?\n\n"
        "• Documents collectés, historique d'exécutions et versions supprimés\n"
        "• Fichiers exportés et cache incrémental réinitialisés\n"
        "• L'Univers et vos sources configurées sont conservés."
    )
    btns = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    ans = QMessageBox.question(parent, "Vider les données", msg, btns)
    if ans != QMessageBox.StandardButton.Yes:
        return False
    clear_universe_data(workspace, uid)
    return True
