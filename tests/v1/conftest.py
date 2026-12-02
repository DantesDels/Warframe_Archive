"""Shared pytest configuration for v1: offscreen Qt lifecycle and event flushing."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest  # noqa: E402

_SESSION_QT_APP: Any = None


@pytest.fixture(autouse=True)
def _flush_qt_events() -> Generator[None, None, None]:
    """Keep a live QApplication reference once created and flush deferred deletes."""
    global _SESSION_QT_APP  # noqa: PLW0603
    yield
    try:
        from PySide6.QtWidgets import QApplication

        inst = QApplication.instance()
        if inst is not None:
            _SESSION_QT_APP = inst
            inst.processEvents()
    except ImportError:
        pass
