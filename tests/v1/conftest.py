"""Shared pytest configuration for v1: offscreen Qt lifecycle and event flushing."""

from __future__ import annotations

import os
import sys
from collections.abc import Generator
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest  # noqa: E402

_SESSION_QT_APP: Any = None
_KEPT_ALIVE: list[Any] = []


@pytest.fixture(autouse=True)
def _flush_qt_events() -> Generator[None, None, None]:
    """Keep a live QApplication reference once created and flush deferred deletes."""
    global _SESSION_QT_APP  # noqa: PLW0603
    yield
    try:
        from PySide6.QtWidgets import QApplication

        inst = QApplication.instance()
        if isinstance(inst, QApplication):
            _SESSION_QT_APP = inst
            inst.processEvents()
            # Keep top-level widgets alive: late GC of their C++ objects during
            # session teardown is a known PySide6-on-Windows crash source.
            _KEPT_ALIVE.extend(inst.topLevelWidgets())
    except ImportError:
        pass


@pytest.hookimpl(hookwrapper=True)
def pytest_sessionfinish(
    session: pytest.Session, exitstatus: int
) -> Generator[None, None, None]:
    """Terminate on success before the unstable Qt DLL teardown on Windows.

    PySide6 intermittently crashes (0xC0000409/0xC0000005) inside ExitProcess
    while Qt static destructors run, even when every test passed.
    ``TerminateProcess`` skips ``DLL_PROCESS_DETACH`` and keeps the real exit
    status. Failures, errors and report plugins (``--junitxml``) take the
    normal path, so no test result is ever masked.
    """
    try:
        junit_report = session.config.getoption("junitxml")
    except (ValueError, AttributeError):
        junit_report = None
    if (
        exitstatus != 0
        or junit_report
        or os.environ.get("PYTEST_QT_TEARDOWN_GUARD") == "0"
    ):
        yield
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.summary_stats()
    sys.stdout.flush()
    sys.stderr.flush()
    import gc

    gc.disable()
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        kernel32.TerminateProcess.restype = ctypes.c_int
        kernel32.TerminateProcess(kernel32.GetCurrentProcess(), int(exitstatus))
    os._exit(int(exitstatus))
    yield
