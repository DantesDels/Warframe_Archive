"""Observer adapter and limit mapping for the execution worker."""

from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

from ...observability.deadline import DEFAULT_SOURCE_TIMEOUT
from ...settings import Settings
from ...use_cases.apply_result import apply_result
from ...use_cases.pending_children_store import (
    MAX_PENDING_CHILDREN_PER_RUN,
    MAX_PENDING_CHILDREN_PER_SOURCE,
)
from ..workspace import WorkshopWorkspace

if TYPE_CHECKING:
    from ..worker import ExecutionWorker


class _WorkerObserver:
    def __init__(self, worker: ExecutionWorker) -> None:
        self.worker = worker

    def progress(self, percent: int, step: str) -> None:
        self.worker.emit_progress(percent, step)

    def log(self, message: str) -> None:
        self.worker.log.emit(message)

    def event(self, event_type: str, **payload: Any) -> None:
        self.worker.events_log.emit(event_type, payload)


def worker_limits(
    settings: Settings, reporter: Any, control: Any
) -> dict[str, Any]:
    """Build the generic limits mapping passed to all use cases."""
    return {
        "max_pages_per_source": settings.max_pages_per_source,
        "max_depth": settings.max_depth,
        "same_host_only": settings.same_host_only,
        "use_cache": settings.use_cache,
        "incremental": settings.incremental,
        "expand_manifests": settings.expand_manifests,
        "max_manifest_urls": settings.max_manifest_urls,
        "max_pending_children_per_source": getattr(
            settings, "max_pending_children_per_source", MAX_PENDING_CHILDREN_PER_SOURCE
        ),
        "max_pending_children_per_run": getattr(
            settings, "max_pending_children_per_run", MAX_PENDING_CHILDREN_PER_RUN
        ),
        "allowed_languages": getattr(settings, "allowed_languages", ("en",)),
        "review_child_pages": settings.review_child_pages,
        "use_playwright": settings.use_playwright,
        "rag_coupling": settings.rag_coupling,
        "max_concurrency": settings.max_concurrency,
        "per_host_concurrency": settings.per_host_concurrency,
        "per_host_delay": settings.per_host_delay,
        "max_retries": settings.max_retries,
        "graph_enabled": settings.graph_enabled,
        "source_timeout_seconds": DEFAULT_SOURCE_TIMEOUT,
        "reporter": reporter,
        "control": control,
    }


_MUTATED_WORKSPACE_KEYS = ("documents", "document_versions", "runs", "candidates")


def merge_result_in_worker(
    snapshot: Any, result: dict[str, Any], *, on_status: Any = None
) -> None:
    """Merge and persist execution results off the Qt main thread."""
    raw = getattr(snapshot, "raw_data", None)
    if not isinstance(raw, dict):
        return
    if not (result.get("ok") or result.get("cancelled")):
        return
    if callable(on_status) and not result.get("cancelled"):
        on_status(99, "Sauvegarde du workspace...")
    cloned = dict(raw)
    for key in _MUTATED_WORKSPACE_KEYS:
        if isinstance(raw.get(key), list):
            cloned[key] = deepcopy(raw[key])
    ws_path = getattr(snapshot, "workspace_path", None)
    worker_ws = WorkshopWorkspace(data=cloned, path=ws_path)
    apply_result(worker_ws, result)
    result["merged_workspace_data"] = worker_ws.data


def bind_execution_controls(app: Any, worker: Any) -> list[tuple[Any, Any]]:
    """Bind Pause/Reprendre/Annuler directly on UI thread for immediate response."""
    ex = app.execution
    events = getattr(worker, "events", None)

    def _pause() -> None:
        worker.control.pause()
        if events is not None:
            events.emit("run_paused", outcome="paused")
        ex.set_state("paused", "En pause — cliquez sur Reprendre")
        ex.add_log("Exécution mise en pause.")

    def _resume() -> None:
        worker.control.resume()
        if events is not None:
            events.emit("run_resumed", outcome="resumed")
        ex.set_state("running", "Reprise de l'exécution...")
        ex.add_log("Exécution reprise.")

    def _cancel() -> None:
        worker.control.cancel()
        if callable(abort := getattr(worker, "abort_network", None)):
            abort()
        if events is not None:
            events.emit("run_cancel_requested", outcome="cancelling")
        for btn in (ex.pause_btn, ex.resume_btn, ex.cancel_btn):
            btn.setEnabled(False)
        ex.set_progress(-1, "Annulation en cours...")
        ex.add_log("Annulation demandée — arrêt immédiat des requêtes...")

    conns = [
        (ex.pause_btn, _pause),
        (ex.resume_btn, _resume),
        (ex.cancel_btn, _cancel),
    ]
    for button, slot in conns:
        button.clicked.connect(slot)
    return conns
