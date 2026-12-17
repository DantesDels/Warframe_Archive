"""Cooperative controls for universe execution."""

from __future__ import annotations

import threading
from collections.abc import Callable


class RunControl:
    """Pause/cancel/checkpoint control shared with worker."""

    def __init__(self) -> None:
        self._pause = threading.Event()
        self._cancel = threading.Event()
        self._resume = threading.Event()
        self._resume.set()
        self._lock = threading.Lock()
        self._abort_hooks: list[Callable[[], None]] = []

    def register_abort(self, callback: Callable[[], None]) -> None:
        """Register an abort hook invoked immediately on cancel()."""
        with self._lock:
            self._abort_hooks.append(callback)
        if self._cancel.is_set():
            self._safe_call(callback)

    def unregister_abort(self, callback: Callable[[], None]) -> None:
        """Remove a previously registered abort hook."""
        with self._lock:
            self._abort_hooks = [cb for cb in self._abort_hooks if cb is not callback]

    @staticmethod
    def _safe_call(callback: Callable[[], None]) -> None:
        try:
            callback()
        except Exception:  # noqa: BLE001
            pass

    def pause(self) -> None:
        self._pause.set()
        self._resume.clear()

    def resume(self) -> None:
        self._pause.clear()
        self._resume.set()

    def cancel(self) -> None:
        self._cancel.set()
        self._resume.set()
        with self._lock:
            hooks = list(self._abort_hooks)
        for hook in hooks:
            self._safe_call(hook)

    def is_paused(self) -> bool:
        return self._pause.is_set()

    def is_cancelled(self) -> bool:
        return self._cancel.is_set()

    def wait_if_paused(self, timeout: float = 0.2) -> bool:
        while self._pause.is_set() and not self._cancel.is_set():
            self._resume.wait(timeout=timeout)
        return not self._cancel.is_set()

    def checkpoint(self, path, payload) -> None:
        from ..storage import write_json

        write_json(path, payload)
