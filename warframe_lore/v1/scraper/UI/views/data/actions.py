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
from .ai_prefs import (
    format_synthesis_summary,
    load_llm_preferences,
    persist_llm_preferences,
)
from .cleanup import clear_universe_data, export_dir_for

__all__ = [
    "AiSynthesisWorker",
    "confirm_clear_universe",
    "format_synthesis_summary",
    "launch_ai_synthesis",
    "load_llm_preferences",
    "persist_llm_preferences",
]


class AiSynthesisWorker(QThread):
    """Run GraphEngine + ObsidianSynthesizer off the UI thread with cooperative stop."""

    finished_ok = Signal(object)
    failed = Signal(str)
    status_text = Signal(str)

    def __init__(
        self, run_dir: Path, config: AiSynthesisConfig, parent: QWidget | None = None,
        *, workspace: Any = None, universe_id: str = "",
    ) -> None:
        super().__init__(parent)
        self._run_dir, self._config = run_dir, config
        self._workspace, self._universe_id = workspace, universe_id
        self.stop_event = Event()

    def request_stop(self) -> None:
        """Signal GraphEngine/Synthesizer to stop cleanly after the active batch."""
        self.stop_event.set()

    def run(self) -> None:
        cb = lambda d, t, e: self.status_text.emit(  # noqa: E731
            f"⏹ Arrêter ({d}/{t} lots · {e} ent.)"
        )
        try:
            out = run_ai_synthesis(
                self._run_dir, self._config, workspace=self._workspace,
                universe_id=self._universe_id, on_progress=cb,
                on_stage_status=self.status_text.emit, stop_event=self.stop_event,
            )
            self.finished_ok.emit(out)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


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
    worker = AiSynthesisWorker(
        run_dir, dlg.result_config, parent, workspace=workspace, universe_id=universe_id
    )
    worker_slot[0] = worker

    def _reset() -> None:
        worker_slot[0] = None
        ai_btn.setEnabled(True)
        ai_btn.setText("Traiter par IA & Rédiger")

    worker.status_text.connect(ai_btn.setText)
    worker.finished_ok.connect(
        lambda out: (
            _reset(),
            on_done(out),
            QMessageBox.information(
                parent, "Synthèse IA terminée", format_synthesis_summary(out)
            ),
        )
    )
    worker.failed.connect(
        lambda msg: (
            _reset(),
            QMessageBox.critical(parent, "Erreur traitement IA", msg),
        )
    )
    worker.start()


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
