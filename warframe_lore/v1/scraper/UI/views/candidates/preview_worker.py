"""Non-blocking child-page preview for the candidates table."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import QMessageBox

from ....collect.http import HttpClient
from ....settings import SettingsStore
from ....use_cases.review_children import preview_child_candidates
from ...runtime.main_thread_bridge import MainThreadBridge
from ...runtime.work_launcher import WorkLauncher

_PREVIEW_ATTRS = (
    "_preview_thread",
    "_preview_worker",
    "_preview_launcher",
    "_preview_bridge",
)


class PreviewWorker(QObject):
    """Fetch child pages inside a worker thread."""

    finished = Signal(object)

    def __init__(
        self,
        workspace: Any,
        universe: dict[str, Any],
        locations: str | list[str],
    ) -> None:
        super().__init__()
        self.workspace = workspace
        self.universe = universe
        raw = [locations] if isinstance(locations, str) else list(locations)
        self.locations = [str(loc).strip() for loc in raw if str(loc).strip()]
        self.location = self.locations[0] if self.locations else ""

    def run(self) -> None:
        ws_path = getattr(self.workspace, "path", None)
        use_pw = False
        if ws_path is not None:
            cfg = SettingsStore(ws_path.parent / "settings.json").load()
            use_pw = cfg.use_playwright
        client = HttpClient()
        total, scanned, errors = 0, 0, []
        for loc in self.locations:
            try:
                children = preview_child_candidates(
                    self.workspace, self.universe, loc,
                    client=client, use_playwright=use_pw,
                )
                total += len(children)
                scanned += 1
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{loc}: {exc}")
        if scanned > 0 or not errors:
            self.finished.emit({
                "ok": True, "count": total, "scanned": scanned, "errors": errors,
            })
        else:
            self.finished.emit({"ok": False, "error": errors[0]})


def start_preview(
    owner: Any,
    workspace: Any,
    universe: dict[str, Any],
    locations: str | list[str],
    on_change: Callable[[], None],
) -> None:
    """Launch a preview without blocking the UI thread."""
    existing = getattr(owner, "_preview_thread", None)
    if existing is not None and existing.isRunning():
        return
    thread = QThread()
    worker = PreviewWorker(workspace, universe, locations)
    launcher = WorkLauncher()
    worker.moveToThread(thread)
    launcher.requested.connect(worker.run, Qt.ConnectionType.QueuedConnection)
    thread.started.connect(launcher.launch)
    thread.finished.connect(launcher.deleteLater)
    bridge = MainThreadBridge(lambda result: _finish(owner, result, on_change))
    worker.finished.connect(bridge.on_value, Qt.ConnectionType.QueuedConnection)
    owner._preview_thread = thread
    owner._preview_worker = worker
    owner._preview_launcher = launcher
    owner._preview_bridge = bridge
    thread.start()


def _finish(
    owner: Any, result: object, on_change: Callable[[], None]
) -> None:
    payload = result if isinstance(result, dict) else {}
    if payload.get("ok"):
        count = int(payload.get("count", 0))
        scanned = int(payload.get("scanned", 1))
        errors = payload.get("errors") or []
        scope = f" depuis {scanned} candidat(s)" if scanned > 1 else ""
        extra = f" ({len(errors)} erreur(s))" if errors else ""
        msg = (
            f"{count} page(s) enfant(s) ajoutée(s){scope} "
            f"comme candidats à valider{extra}."
        )
        QMessageBox.information(None, "Prévisualisation", msg)
        on_change()
    else:
        QMessageBox.warning(
            None,
            "Prévisualisation",
            f"Impossible de prévisualiser : {payload.get('error', '')}",
        )
    thread = getattr(owner, "_preview_thread", None)
    if thread is not None:
        thread.quit()
        thread.wait(2000)
    for name in _PREVIEW_ATTRS:
        setattr(owner, name, None)
