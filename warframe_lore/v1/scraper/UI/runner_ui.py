"""Background execution orchestration for the PySide6 UI."""

from __future__ import annotations

from typing import Any, cast

from PySide6.QtCore import Qt, QThread

from ..use_cases.apply_result import apply_result
from .runtime.execution_events import format_event
from .runtime.main_thread_bridge import MainThreadBridge
from .runtime.snapshot import Snapshot
from .runtime.snapshot import snapshot as _snapshot
from .runtime.work_launcher import WorkLauncher
from .runtime.worker_support import bind_execution_controls
from .worker import ExecutionWorker

_Snapshot = Snapshot


def start_execution(app: Any, plan: Any) -> None:
    if getattr(app, "_thread", None) and app._thread.isRunning():
        app.execution.set_state("busy")
        return app.execution.add_log("Une exécution est déjà en cours.")
    disc = getattr(app, "_discovery_thread", None)
    if disc is not None and disc.isRunning():
        app.execution.set_state("busy")
        return app.execution.add_log("Une découverte est déjà en cours.")
    cleanup_execution(app)
    app.execution.reset()
    app.execution.set_state("running", "Lancement de l'exécution...")
    thread = QThread(app)
    worker = ExecutionWorker(
        plan, _snapshot(app.workspace), app.data_path.parent / "exports"
    )
    launcher = WorkLauncher()
    worker.moveToThread(thread)
    launcher.requested.connect(worker.run, Qt.ConnectionType.QueuedConnection)
    thread.started.connect(launcher.launch)
    thread.finished.connect(launcher.deleteLater)
    worker.progress.connect(app.execution.set_progress)
    worker.log.connect(app.execution.add_log)
    bridge = MainThreadBridge(lambda t, p: _log_event(app, t, p))
    worker.events_log.connect(bridge.on_event, Qt.ConnectionType.QueuedConnection)
    _connect_controls(app, worker)
    app._worker, app._thread, app._launcher, app._execution_event_bridge = (
        worker, thread, launcher, bridge,
    )
    worker.finished.connect(
        app._on_execution_finished, Qt.ConnectionType.QueuedConnection
    )
    thread.start()


def _log_event(app: Any, event_type: str, payload: Any) -> None:
    if message := format_event(event_type, payload):
        app.execution.add_log(message)


def _connect_controls(app: Any, worker: ExecutionWorker) -> None:
    app._control_connections = bind_execution_controls(app, worker)


def _disconnect_controls(app: Any) -> None:
    for button, slot in getattr(app, "_control_connections", []):
        try:
            button.clicked.disconnect(slot)
        except (RuntimeError, TypeError):
            pass
    app._control_connections = []


def cleanup_execution(app: Any, *, stop: bool = True) -> None:
    """Disconnect controls, stop the worker thread and release Qt objects."""
    thread, worker = getattr(app, "_thread", None), getattr(app, "_worker", None)
    _disconnect_controls(app)
    if stop and worker is not None:
        worker.control.cancel()
        worker.abort_network()
    if thread is not None:
        try:
            if thread.isRunning():
                thread.quit()
                thread.wait(2000)
            thread.deleteLater()
        except RuntimeError:
            pass
    app._worker = app._thread = app._launcher = app._execution_event_bridge = None


def handle_finished(app: Any, result: object) -> None:
    if thread := getattr(app, "_thread", None):
        thread.quit()
    res = cast(dict[str, Any], result) if isinstance(result, dict) else None
    if res is not None and (res.get("ok") or res.get("cancelled")):
        merged = res.get("merged_workspace_data")
        if isinstance(merged, dict):
            app.workspace.data = merged
        else:
            apply_result(app.workspace, res)
    st = "error"
    if res and res.get("cancelled"):
        st = "cancelled"
    elif res and res.get("ok"):
        st = "done"
    app.execution.set_state(st)
    app.refresh()
    cleanup_execution(app, stop=False)
